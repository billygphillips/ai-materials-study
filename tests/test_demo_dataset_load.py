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

    monkeypatch.setattr("agents.harness.build_demo_dataset", boom)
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


# Config changes, the builder's environment, caps and visitor ids (review of #124) ------------


def _change_config(tmp_path: Path, name: str, title_suffix: str) -> Path:
    """A copy of the repo's study files with `name`'s title changed (so its hash changes)."""
    import shutil

    from tests.session_builders import ROOT

    root = tmp_path / "repo"
    if not root.exists():
        for folder in ("config", "materials", "aids"):
            shutil.copytree(ROOT / folder, root / folder)
    path = root / "config" / f"{name}.yaml"
    text = path.read_text()
    assert "title:" in text
    path.write_text(text.replace("title:", f"title: {title_suffix} ", 1))
    return root


def test_a_changed_config_gets_its_own_dataset_and_the_old_one_goes(tmp_path: Path) -> None:
    root = _change_config(tmp_path, "hints_demo", "")  # a copy, unchanged yet
    url = f"sqlite:///{tmp_path / 'c.db'}"
    kwargs = {"study_root": root}
    api = make_app(url, **kwargs)
    first = load_demo_dataset(api.app)
    assert set(first) == set(STUDIES)
    hash1 = api.app.state.studies["hints_demo"].config.model_dump_json()
    _change_config(tmp_path, "hints_demo", "Changed")
    api2 = make_app(url, **kwargs)
    new_pk = api2.app.state.studies["hints_demo"].study_pk
    old_pk = api.app.state.studies["hints_demo"].study_pk
    assert new_pk != old_pk
    assert api2.app.state.studies["hints_demo"].config.model_dump_json() != hash1
    assert set(load_demo_dataset(api2.app)) == {"hints_demo"}
    engine = api2.app.state.engine
    with Session(engine) as db:
        rows = db.execute(
            select(StudySession.study_pk, func.count())
            .where(StudySession.study_id == "hints_demo")
            .group_by(StudySession.study_pk)
        ).all()
        assert rows == [(new_pk, 75)]
        marks = set(db.scalars(select(SharedDatasetLoad.study_pk)))
        assert old_pk not in marks
    assert counts(engine)[("strategy_demo", "simulated")] == 60  # the other study is untouched
    assert load_demo_dataset(api2.app) == {}


def test_the_build_leaves_the_client_address_warning_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from api import clientip

    monkeypatch.setenv("CLIENT_IP_MODE", "header")
    monkeypatch.setattr(clientip, "_warned", False)
    build_demo_dataset(f"sqlite:///{tmp_path / 'w.db'}", n_simulated=2, bots_per_kind=1)
    assert clientip._warned is False


def test_a_visitors_id_does_not_stop_the_load(tmp_path: Path) -> None:
    from api import repository as repo
    from engine.assign import assign
    from engine.state import make_state
    from tests.session_builders import ROOT, T0, load

    api = make_app(f"sqlite:///{tmp_path / 'v.db'}")
    with Session(api.app.state.engine) as db:
        wanted = db.scalar(select(StudySession.participant_id).limit(1))
    assert wanted is None
    # Find an id the dataset uses by building one, then let a visitor take it first.
    ref = f"sqlite:///{tmp_path / 'ref.db'}"
    build_demo_dataset(ref, n_simulated=1, bots_per_kind=1)
    with Session(make_engine(ref)) as db:
        taken = db.scalar(
            select(StudySession.participant_id).where(
                StudySession.study_id == "hints_demo", StudySession.participant_type == "human_demo"
            )
        )
    assert taken
    config, cells = load("hints_demo")
    study_pk = api.app.state.studies["hints_demo"].study_pk
    with Session(api.app.state.engine) as db, db.begin():
        study = db.get(__import__("api.models", fromlist=["Study"]).Study, study_pk)
        state = make_state(config, assign(cells, 0, config=config).cell, 1, root=ROOT, now=T0)
        repo.create_session(
            db,
            study,
            state,
            participant_id=taken,
            experiment_id="e",
            participant_type="human_demo",
            now=T0,
        )
    assert set(load_demo_dataset(api.app)) == set(STUDIES)
    with Session(api.app.state.engine) as db:
        shared = db.scalar(
            select(func.count())
            .select_from(StudySession)
            .where(StudySession.study_id == "hints_demo", StudySession.shared_dataset.is_(True))
        )
    assert shared == 75
