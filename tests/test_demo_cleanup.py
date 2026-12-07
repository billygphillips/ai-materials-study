"""Deleting old demo data (#54): what goes, what stays, and that the caps free up."""

import contextlib
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from agents.harness import build_demo_dataset
from api import repository as repo
from api.cleanup import DEMO_RETENTION, cleanup_demo_data
from api.db import make_engine
from api.models import AssignmentCounter, ResponseRow, StudySession
from cli.__main__ import main as cli_main
from engine.assign import assign
from engine.state import make_state
from tests.session_builders import ROOT, T0, load, play
from tests.test_api_participant import Api, build_api, set_caps

NOW = T0 + timedelta(days=5)  # the clock of these tests; sessions are "created" before it
OLD = NOW - DEMO_RETENTION - timedelta(minutes=1)
RECENT = NOW - DEMO_RETENTION + timedelta(minutes=1)


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Api:
    return build_api(tmp_path, monkeypatch)


def add_session(
    api: Api,
    participant_id: str,
    created: object,
    *,
    participant_type: str = "human_demo",
    mode: str = "demo",
    finished: bool = True,
) -> str:
    """Store a session (with answers when `finished`) created at `created`, in a study of the
    given mode. A live study is a second row (different config hash) for the same files."""
    config, cells = load("strategy_demo")
    # The state is built from the demo config (a live one fails the launch guard on these
    # invented materials); only the study row's mode differs.
    row_config = config.model_copy(update={"mode": mode})
    with api.db() as db, db.begin():
        study = repo.create_study(db, row_config, root=ROOT, now=T0)
        counter = repo.allocate_counter(db, study)
        state = make_state(config, assign(cells, counter, config=config).cell, 1, root=ROOT, now=T0)
        if finished:
            state = play(config, cells[0], seed=counter + 1, state=state)
        row, _token = repo.create_session(
            db,
            study,
            state,
            participant_id=participant_id,
            experiment_id="e",
            participant_type=participant_type,
            now=created,
        )
        return row.id


def count(api: Api, model: type) -> int:
    with api.db() as db:
        return db.scalar(select(func.count()).select_from(model)) or 0


def ids(api: Api) -> set[str]:
    with api.db() as db:
        return {r.participant_id for r in db.scalars(select(StudySession))}


def clean(api: Api, **kw: object):
    return cleanup_demo_data(api.app.state.engine, now=NOW, **kw)


def test_old_demo_sessions_go_with_their_responses_and_recent_ones_stay(api: Api) -> None:
    old_id = add_session(api, "old", OLD)
    add_session(api, "old-unfinished", OLD, finished=False)
    add_session(api, "recent", RECENT)
    responses_before = count(api, ResponseRow)
    with api.db() as db:
        old_responses = db.scalar(
            select(func.count()).select_from(ResponseRow).where(ResponseRow.session_id == old_id)
        )
    assert old_responses and old_responses > 5

    result = clean(api)

    assert (result.sessions, result.responses) == (2, old_responses)
    assert result.events >= 0 and not result.dry_run
    assert ids(api) == {"recent"}
    assert count(api, ResponseRow) == responses_before - old_responses
    assert clean(api).sessions == 0  # running it again changes nothing


def test_live_mode_data_is_never_deleted(api: Api) -> None:
    add_session(api, "live-human", OLD, participant_type="human", mode="live")
    add_session(api, "live-demo-type", OLD, mode="live")  # even a human_demo label
    add_session(api, "demo-human", OLD, participant_type="human")  # not a demo visitor label
    add_session(api, "demo-visitor", OLD)
    clean(api)
    assert ids(api) == {"live-human", "live-demo-type", "demo-human"}


def test_other_participant_types_are_kept(api: Api) -> None:
    for kind in ("bot", "llm_agent", "simulated"):
        add_session(api, kind, OLD, participant_type=kind)
    clean(api)
    assert ids(api) == {"bot", "llm_agent", "simulated"}


def test_dry_run_counts_and_deletes_nothing(api: Api) -> None:
    add_session(api, "old", OLD)
    result = clean(api, dry_run=True)
    assert result.sessions == 1 and result.responses > 5 and result.dry_run
    assert ids(api) == {"old"}


def test_the_shared_demo_dataset_is_never_deleted(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'dataset.db'}"
    build_demo_dataset(url, seed=1, n_simulated=4, bots_per_kind=1)
    engine = make_engine(url)
    far_future = T0 + timedelta(days=400)  # every session is far older than 24 hours
    with Session(engine) as db:
        types = {t for (t,) in db.execute(select(StudySession.participant_type)).all()}
        before = db.scalar(select(func.count()).select_from(StudySession))
        responses = db.scalar(select(func.count()).select_from(ResponseRow))
    # The dataset has simulated people, declared bots and the undeclared bot stored as a visitor.
    assert {"simulated", "bot", "human_demo"} <= types
    result = cleanup_demo_data(engine, now=far_future)
    assert result.sessions == 0
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(StudySession)) == before
        assert db.scalar(select(func.count()).select_from(ResponseRow)) == responses
    engine.dispose()


def test_demo_cap_frees_up_after_cleanup_and_balance_continues(api: Api) -> None:
    set_caps(api, "strategy_demo", max_sessions=2)
    assert api.start(participant_id="a").status_code == 201
    assert api.start(participant_id="b").status_code == 201
    full = api.start(participant_id="c")
    assert full.status_code == 409 and "full" in full.json()["detail"]
    # The visitors' sessions get old. After cleanup the demo is not "full" any more, even
    # though the assignment counter (2) is already at the cap.
    with api.db() as db, db.begin():
        db.execute(update(StudySession).values(created_at=OLD))
    assert clean(api).sessions == 2
    with api.db() as db:
        assert db.scalar(select(AssignmentCounter.allocated)) == 2  # the counter is not reset
    for name in ("d", "e"):
        assert api.start(participant_id=name).status_code == 201
    assert api.start(participant_id="f").status_code == 409  # the cap still holds
    cells = api.app.state.studies["strategy_demo"].cells
    with api.db() as db:
        assert repo.count_sessions(db, "strategy_demo") == 2
        got = [
            r.cell_id for r in db.scalars(select(StudySession).order_by(StudySession.created_at))
        ]
    # Guaranteed: the counter carries on (2, 3), so the new sessions get cells[2 % n] and
    # cells[3 % n], not cells 0 and 1 again.
    n = len(cells)
    assert got == [cells[2 % n].id, cells[3 % n].id]


def test_live_cap_counts_the_counter_and_is_unchanged() -> None:
    config, cells = load("strategy_demo")
    live = config.model_copy(update={"mode": "live"})
    assert assign(cells, live.caps.max_sessions - 1, config=live).cell in cells
    from engine.assign import AssignmentError

    with pytest.raises(AssignmentError, match="full"):
        assign(cells, live.caps.max_sessions, config=live)


def test_cleanup_runs_when_the_api_starts(api: Api) -> None:
    # The app uses the real clock, so the session must be old in real time.
    add_session(api, "old", datetime(2026, 1, 1, tzinfo=UTC))
    # Starting the app (its lifespan) runs the cleanup in the background.
    with TestClient(api.app):
        for _ in range(100):
            if not ids(api):
                break
            time.sleep(0.05)
    assert ids(api) == set()


def test_cli_cleanup_demo_with_dry_run(api: Api, capsys: pytest.CaptureFixture[str]) -> None:
    long_ago = datetime(2026, 1, 1, tzinfo=UTC)  # the command uses the real clock
    add_session(api, "old", long_ago)
    add_session(api, "live", long_ago, participant_type="human", mode="live")
    assert cli_main(["cleanup-demo", "--database-url", api.url, "--dry-run"]) == 0
    assert "would delete 1 demo sessions" in capsys.readouterr().out
    assert ids(api) == {"old", "live"}
    assert cli_main(["cleanup-demo", "--database-url", api.url]) == 1  # no --yes
    assert "--yes" in capsys.readouterr().out
    assert ids(api) == {"old", "live"}
    assert cli_main(["cleanup-demo", "--database-url", api.url, "--yes"]) == 0
    assert "deleted 1 demo sessions" in capsys.readouterr().out
    assert ids(api) == {"live"}


def test_cli_cleanup_demo_needs_a_database(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert cli_main(["cleanup-demo"]) == 1
    assert "DATABASE_URL" in capsys.readouterr().out


def test_cli_hides_the_password(capsys: pytest.CaptureFixture[str]) -> None:
    # Nothing listens here: the dry run fails to connect, but the target is printed first.
    with contextlib.suppress(Exception):
        cli_main(
            ["cleanup-demo", "--database-url", "postgresql://u:s3cret@127.0.0.1:1/db", "--dry-run"]
        )
    out = capsys.readouterr().out
    assert "s3cret" not in out and "127.0.0.1" in out


def test_reported_count_is_the_rows_really_deleted(api: Api, monkeypatch) -> None:
    import api.cleanup as module

    # The select finds a session that another process has already deleted: nothing is
    # deleted by this call, so it must not report one.
    monkeypatch.setattr(module, "expired_demo_session_ids", lambda db, *, now: ["already-gone"])
    with Session(api.app.state.engine) as db, db.begin():
        result = module.delete_expired_demo_sessions(db, now=NOW)
    assert result.sessions == 0
