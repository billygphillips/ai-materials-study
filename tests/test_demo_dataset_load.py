"""Loading the shared demo dataset when the API starts (#123)."""

import asyncio
import os
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agents.harness import DEMO_CLOCK_START, build_demo_dataset, make_app
from api.cleanup import DEMO_RETENTION, cleanup_demo_data
from api.db import make_engine
from api.demo_dataset import _claim, load_demo_dataset, start_background_load
from api.models import ResponseRow, SharedDatasetLoad, StudySession
from api.studies import LoadedStudy

STUDIES = ("strategy_demo", "hints_demo")


def counts(engine, *, shared: bool | None = None) -> dict[tuple[str, str], int]:
    """Sessions per (study id, participant type)."""
    query = select(StudySession.study_id, StudySession.participant_type, func.count()).group_by(
        StudySession.study_id, StudySession.participant_type
    )
    if shared is not None:
        query = query.where(StudySession.shared_dataset.is_(shared))
    with Session(engine) as db:
        return {(s, t): n for s, t, n in db.execute(query)}


@pytest.fixture(scope="module")
def loaded(tmp_path_factory: pytest.TempPathFactory):
    """An app on a fresh SQLite file, after one load; the built reference file next to it."""
    folder = tmp_path_factory.mktemp("load")
    api = make_app(f"sqlite:///{folder / 'app.db'}")
    first = load_demo_dataset(api.app)
    reference = f"sqlite:///{folder / 'reference.db'}"
    summary = build_demo_dataset(reference)
    return api, first, reference, summary


def test_loads_every_demo_study_and_marks_it_shared(loaded) -> None:
    api, first, _reference, _summary = loaded
    engine = api.app.state.engine
    assert set(first) == set(STUDIES)
    assert all(n > 0 for n in first.values())
    assert counts(engine, shared=False) == {}
    assert sum(counts(engine, shared=True).values()) == sum(first.values())
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ResponseRow)) > 0
        assert db.scalar(select(func.count()).select_from(SharedDatasetLoad)) == 2


def test_counts_match_cli_demo_dataset(loaded) -> None:
    api, _first, reference, summary = loaded
    wanted = {(s, t): n for s, by_type in summary.items() for t, n in by_type.items()}
    assert counts(api.app.state.engine) == wanted

    # Same generator and seed: the same participants, cells and server seeds.
    def rows(engine):
        with Session(engine) as db:
            return sorted(
                db.execute(
                    select(
                        StudySession.study_id,
                        StudySession.participant_id,
                        StudySession.cell_id,
                        StudySession.seed,
                        StudySession.status,
                    )
                ).all()
            )

    assert rows(api.app.state.engine) == rows(make_engine(reference))


def test_a_second_start_loads_nothing_more(loaded) -> None:
    api, _first, _reference, _summary = loaded
    before = counts(api.app.state.engine)
    assert load_demo_dataset(api.app) == {}
    assert counts(api.app.state.engine) == before


def test_a_claim_by_another_process_is_respected(tmp_path: Path) -> None:
    api = make_app(f"sqlite:///{tmp_path / 'a.db'}")
    studies = api.app.state.studies
    # Another process has claimed hints_demo but not finished (nothing visible yet).
    with Session(api.app.state.engine) as db, db.begin():
        assert _claim(db, studies["hints_demo"].study_pk, DEMO_CLOCK_START)
        assert not _claim(db, studies["hints_demo"].study_pk, DEMO_CLOCK_START)  # second try
    assert set(load_demo_dataset(api.app)) == {"strategy_demo"}
    assert {s for s, _t in counts(api.app.state.engine)} == {"strategy_demo"}


def test_a_live_study_is_never_loaded(tmp_path: Path) -> None:
    api = make_app(f"sqlite:///{tmp_path / 'live.db'}")
    studies = api.app.state.studies
    api.app.state.studies = {
        sid: LoadedStudy(
            loaded.config.model_copy(update={"mode": "live"}),
            loaded.cells,
            loaded.study_pk,
        )
        for sid, loaded in studies.items()
    }
    assert load_demo_dataset(api.app) == {}
    assert counts(api.app.state.engine) == {}


def test_a_failed_build_leaves_no_marker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = make_app(f"sqlite:///{tmp_path / 'f.db'}")

    def boom(*_a, **_k):
        raise RuntimeError("build failed")

    monkeypatch.setattr("api.demo_dataset.build_demo_dataset", boom)
    with pytest.raises(RuntimeError):
        load_demo_dataset(api.app)
    with Session(api.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(SharedDatasetLoad)) == 0


def test_the_cleanup_keeps_the_dataset(loaded) -> None:
    api, _first, _reference, _summary = loaded
    before = counts(api.app.state.engine)
    far_future = DEMO_CLOCK_START + DEMO_RETENTION + timedelta(days=30)
    cleanup_demo_data(api.app.state.engine, now=far_future)
    assert counts(api.app.state.engine) == before


def test_the_setting_turns_it_off_and_the_task_runs_it(tmp_path: Path) -> None:
    api = make_app(f"sqlite:///{tmp_path / 's.db'}")

    async def run(enabled: bool) -> None:
        api.app.state.settings.load_demo_dataset = enabled
        task = start_background_load(api.app)
        assert (task is not None) is enabled
        if task:
            await task

    asyncio.run(run(False))
    assert counts(api.app.state.engine) == {}
    asyncio.run(run(True))
    assert set(s for s, _t in counts(api.app.state.engine)) == set(STUDIES)


@pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"), reason="needs a throwaway Postgres (TEST_POSTGRES_URL)"
)
def test_two_concurrent_starts_load_once_on_postgres() -> None:
    url = os.environ["TEST_POSTGRES_URL"]
    from sqlalchemy import text

    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    first = make_app(url)
    second = make_app(url)
    results: list[dict[str, int]] = []
    threads = [
        threading.Thread(target=lambda a=a: results.append(load_demo_dataset(a.app)))
        for a in (first, second)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(len(r) for r in results) == [0, 2]
    assert sum(counts(engine).values()) == 150


def test_the_dataset_does_not_use_up_a_demo_cap(loaded) -> None:
    from api import repository as repo

    api, _first, _reference, _summary = loaded
    with Session(api.app.state.engine) as db:
        assert repo.count_sessions(db, "strategy_demo") > 0
        assert repo.count_sessions(db, "strategy_demo", exclude_shared=True) == 0


def test_building_never_changes_the_process_environment(tmp_path: Path) -> None:
    before = dict(os.environ)
    make_app(f"sqlite:///{tmp_path / 'env.db'}")
    assert dict(os.environ) == before
