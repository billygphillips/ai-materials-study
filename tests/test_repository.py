"""Models, migration and repository, on SQLite (a temporary file per test)."""

import threading
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api import repository as repo
from api.db import make_engine
from api.models import AssignmentCounter, Base, ResponseRow, StudySession
from engine.assign import assign
from engine.config import config_hash
from engine.state import SessionState, make_state
from tests.session_builders import CLEAN_SECONDS, ROOT, T0, load, play

NOW = T0


def alembic_config(url: str, monkeypatch: pytest.MonkeyPatch) -> Config:
    monkeypatch.setenv("DATABASE_URL", url)
    return Config(str(ROOT / "alembic.ini"))


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Engine:
    """A SQLite database built by the real migration, so the tests see the real schema."""
    url = f"sqlite:///{tmp_path / 'repo.db'}"
    command.upgrade(alembic_config(url, monkeypatch), "head")
    return make_engine(url)


def new_state(counter: int = 0, seed: int = 1) -> SessionState:
    config, cells = load("strategy_demo")
    assignment = assign(cells, counter, config=config)
    return make_state(config, assignment.cell, seed, root=ROOT, now=NOW)


def make_study(db: Session):
    config, _ = load("strategy_demo")
    return repo.create_study(db, config, root=ROOT, now=NOW)


# Migration ------------------------------------------------------------------------------


def test_migration_upgrade_and_downgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    cfg = alembic_config(url, monkeypatch)
    tables = {"studies", "assignment_counters", "sessions", "responses"}
    command.upgrade(cfg, "head")
    assert tables <= set(inspect(make_engine(url)).get_table_names())
    command.downgrade(cfg, "0001")
    assert not tables & set(inspect(make_engine(url)).get_table_names())
    command.upgrade(cfg, "head")
    assert tables <= set(inspect(make_engine(url)).get_table_names())


def test_migration_0005_keeps_data_on_an_existing_sqlite_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sessions and responses exist before the batch rebuild of the sessions table (foreign
    keys are on in the app's engine); they must survive up and down, and be usable after."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    cfg = alembic_config(url, monkeypatch)
    command.upgrade(cfg, "head")
    engine = make_engine(url)
    with Session(engine) as db, db.begin():
        create(db)  # a session with no answers yet
        study = make_study(db)
        config, cells = load("strategy_demo")
        done = play(config, cells[0], seed=3)  # a finished session, with responses
        repo.create_session(
            db,
            study,
            done,
            participant_id="p9",
            experiment_id="e",
            participant_type="human",
            now=NOW,
        )
    with engine.connect() as connection:
        before = (
            connection.execute(text("SELECT count(*) FROM sessions")).scalar(),
            connection.execute(text("SELECT count(*) FROM responses")).scalar(),
        )
    assert before[0] == 2 and before[1] > 10
    engine.dispose()

    command.downgrade(cfg, "0004")
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0004")
    command.upgrade(cfg, "head")

    engine = make_engine(url)
    with engine.connect() as connection:
        after = (
            connection.execute(text("SELECT count(*) FROM sessions")).scalar(),
            connection.execute(text("SELECT count(*) FROM responses")).scalar(),
            connection.execute(text("PRAGMA foreign_keys")).scalar(),
        )
        assert connection.execute(text("PRAGMA foreign_key_check")).fetchall() == []
    assert after[:2] == before and after[2] == 1  # the app's engine still enforces keys
    with Session(engine) as db, db.begin():  # and the new type is accepted
        create(db, "sim1", "simulated")


def test_migration_matches_models(engine: Engine) -> None:
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []


# Studies and counters -------------------------------------------------------------------


def test_create_study_stores_snapshot_and_is_idempotent(engine: Engine) -> None:
    config, _ = load("strategy_demo")
    with Session(engine) as db, db.begin():
        study = make_study(db)
        again = make_study(db)
        assert again.id == study.id
        assert study.study_id == config.study_id and study.mode == "demo"
        assert study.config["study_id"] == config.study_id
        assert len(study.problems_sha256) == 64 and len(study.aid_library_sha256) == 64
        assert study.created_at.utcoffset() == timedelta(0)


def test_new_config_hash_is_a_new_study_row_but_participants_stay_unique(
    engine: Engine,
) -> None:
    config, cells = load("strategy_demo")
    edited = config.model_copy(update={"explain_mode": not config.explain_mode})
    assert edited.study_id == config.study_id and config_hash(edited) != config_hash(config)
    with Session(engine) as db, db.begin():
        first = make_study(db)
        assert repo.allocate_counter(db, first) == 0
        assert repo.allocate_counter(db, first) == 1
        create(db, "p1")
        second = repo.create_study(db, edited, root=ROOT, now=NOW)
        assert second.id != first.id and second.config_hash != first.config_hash
        # A new row has its own counter, starting again at 0.
        assert repo.allocate_counter(db, second) == 0
        # The same human participant is still refused under the new config version.
        state = make_state(edited, cells[0], 1, root=ROOT, now=NOW)
        with pytest.raises(repo.DuplicateParticipantError):
            repo.create_session(
                db,
                second,
                state,
                participant_id="p1",
                experiment_id="e",
                participant_type="human",
                now=NOW,
            )


def test_counter_is_sequential_and_never_repeats(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        study = make_study(db)
        assert [repo.allocate_counter(db, study) for _ in range(3)] == [0, 1, 2]
    # A new transaction continues where the last stopped.
    with Session(engine) as db, db.begin():
        study = make_study(db)
        assert repo.allocate_counter(db, study) == 3
        assert repo.allocate_counter(db, study) == 4


def test_rolled_back_allocation_is_not_consumed(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        study = make_study(db)
    with Session(engine) as db:
        study = make_study(db)
        assert repo.allocate_counter(db, study) == 0
        db.rollback()
    with Session(engine) as db, db.begin():
        assert repo.allocate_counter(db, make_study(db)) == 0


def test_concurrent_allocations_are_unique_on_sqlite(engine: Engine) -> None:
    # SQLite allows one writer at a time, so two threads never share a value. (On Postgres
    # the row lock does this; see the PR for the manual check.)
    with Session(engine) as db, db.begin():
        make_study(db)
    got: list[int] = []

    def worker() -> None:
        for _ in range(5):
            with Session(engine) as db, db.begin():
                got.append(repo.allocate_counter(db, make_study(db)))

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(got) == list(range(15))


# Sessions -------------------------------------------------------------------------------


def create(db: Session, participant_id: str = "p1", participant_type: str = "human"):
    study = make_study(db)
    counter = repo.allocate_counter(db, study)
    state = new_state(counter)
    return repo.create_session(
        db,
        study,
        state,
        participant_id=participant_id,
        experiment_id="exp1",
        participant_type=participant_type,
        now=NOW,
    )


def test_session_round_trip_and_random_id(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        row, token = create(db)
        sid = row.id
        state = repo.session_state(row)
        assert len(sid) == 32 and sid != create(db, "p2")[0].id
    with Session(engine) as db:
        loaded = repo.load_session_by_token(db, token)
        assert loaded is not None and loaded.id == sid
        assert repo.session_state(loaded) == state
        assert loaded.cell_id == state.cell.id and loaded.seed == state.seed
        assert loaded.status == "in_progress" and loaded.revision == 0
        assert loaded.created_at.utcoffset() == timedelta(0)


def test_token_lookup_and_token_not_stored(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        row, token = create(db)
    with Session(engine) as db:
        assert repo.load_session_by_token(db, token) is not None
        assert repo.load_session_by_token(db, token + "x") is None
        assert repo.load_session_by_token(db, "") is None
        assert repo.load_session_by_token(db, repo.new_token()) is None
        # The raw token is nowhere in the database; only its SHA-256 is.
        dump = "\n".join(engine.raw_connection().driver_connection.iterdump())
        assert token not in dump
        assert repo.hash_token(token) in dump
        assert db.scalar(select(StudySession.token_hash)) == repo.hash_token(token)


def test_tokens_are_random() -> None:
    assert len({repo.new_token() for _ in range(50)}) == 50
    assert len(repo.hash_token("a")) == 64


def test_one_session_per_human_participant_per_study(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        create(db, "p1")
        with pytest.raises(repo.DuplicateParticipantError):
            create(db, "p1")
        # The failed insert did not break the transaction: other work still goes through.
        create(db, "p2")
        with pytest.raises(repo.DuplicateParticipantError):
            create(db, "p2", "human_demo")
    with Session(engine) as db:
        assert len(db.scalars(select(StudySession)).all()) == 2


def test_bots_and_agents_may_repeat_a_participant_id(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        create(db, "b1", "bot")
        create(db, "b1", "bot")
        create(db, "b1", "llm_agent")


def test_bad_participant_type_is_refused(engine: Engine) -> None:
    with Session(engine) as db, db.begin(), pytest.raises(ValueError):
        create(db, "p1", "robot")


def test_same_participant_id_in_another_study_is_allowed(engine: Engine) -> None:
    other, cells = load("hints_demo")
    with Session(engine) as db, db.begin():
        create(db, "p1")
        study = repo.create_study(db, other, root=ROOT, now=NOW)
        state = make_state(other, cells[0], 1, root=ROOT, now=NOW)
        repo.create_session(
            db,
            study,
            state,
            participant_id="p1",
            experiment_id="e",
            participant_type="human",
            now=NOW,
        )


# Saving an advanced session -------------------------------------------------------------


def advance_to_first_response(state: SessionState) -> SessionState:
    """Advance (consent, instructions, ...) until at least one response is recorded."""
    config = state.config
    return play(config, state.cell, state=state, stop_after_items=0)


def test_save_advanced_session_writes_responses_and_bumps_revision(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        row, token = create(db)
        session_id = row.id
    with Session(engine) as db, db.begin():
        row = repo.load_session_by_token(db, token)
        before = repo.session_state(row)
        after = advance_to_first_response(before)
        repo.save_advanced_session(db, row.id, after, expected_revision=before.revision)
    with Session(engine) as db:
        row = db.get(StudySession, session_id)
        assert row.revision == after.revision > 0
        assert repo.session_state(row) == after
        rows = db.scalars(select(ResponseRow).order_by(ResponseRow.step_index)).all()
        assert [r.step_index for r in rows] == [r.step_index for r in after.responses]
        assert rows[0].kind == after.responses[0].step_kind
        assert rows[0].recorded_at.utcoffset() == timedelta(0)


def test_responses_are_written_once_across_saves(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        row, _ = create(db)
        sid = row.id
        state = repo.session_state(row)
    for stop in (0, 1, 2, None):
        nxt = play(state.config, state.cell, state=state, stop_after_items=stop)
        with Session(engine) as db, db.begin():
            repo.save_advanced_session(db, sid, nxt, expected_revision=state.revision)
        state = nxt
    assert state.status == "complete"
    with Session(engine) as db:
        steps = db.scalars(select(ResponseRow.step_index)).all()
        assert len(steps) == len(set(steps)) == len(state.responses) > 3


def test_stale_save_is_rejected_and_writes_nothing(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        row, token = create(db)
        sid = row.id
        before = repo.session_state(row)
    after = advance_to_first_response(before)
    with Session(engine) as db, db.begin():
        repo.save_advanced_session(db, sid, after, expected_revision=before.revision)
    # A second writer that also loaded revision 0 now tries to save.
    with Session(engine) as db, pytest.raises(repo.StaleRevisionSaveError), db.begin():
        repo.save_advanced_session(db, sid, after, expected_revision=before.revision)
    with Session(engine) as db:
        assert db.get(StudySession, sid).revision == after.revision
        assert len(db.scalars(select(ResponseRow)).all()) == len(after.responses)


def test_save_requires_an_advanced_state(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        row, _ = create(db)
        state = repo.session_state(row)
        with pytest.raises(ValueError):
            repo.save_advanced_session(db, row.id, state, expected_revision=state.revision)


# Frozen state round trip ----------------------------------------------------------------


@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_full_played_state_round_trips_through_json(engine: Engine, name: str) -> None:
    config, cells = load(name)
    final = play(config, cells[0], seconds=CLEAN_SECONDS)
    assert final.status == "complete" and final.responses
    # Through the model JSON dump and back, and through the database column.
    assert SessionState.model_validate(final.model_dump(mode="json")) == final
    with Session(engine) as db, db.begin():
        study = repo.create_study(db, config, root=ROOT, now=NOW)
        row, token = repo.create_session(
            db,
            study,
            final,
            participant_id="p1",
            experiment_id="e",
            participant_type="human",
            now=NOW,
        )
        assert row.status == "complete" and row.ended_at == final.ended_at
    with Session(engine) as db:
        loaded = repo.load_session_by_token(db, token)
        assert repo.session_state(loaded) == final
        assert db.scalar(text("select count(*) from responses")) == len(final.responses)


# Integrity, big numbers and error messages ----------------------------------------------


def test_sqlite_enforces_foreign_keys(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        db.add(AssignmentCounter(study_pk=999, allocated=0))
        with pytest.raises(IntegrityError):
            db.flush()


def test_large_seed_and_response_ms_round_trip(engine: Engine) -> None:
    big = 2**40  # more than a 32-bit integer holds (Postgres would refuse that)
    with Session(engine) as db, db.begin():
        study = make_study(db)
        state = new_state().model_copy(update={"seed": big})
        row, _ = repo.create_session(
            db,
            study,
            state,
            participant_id="p1",
            experiment_id="e",
            participant_type="human",
            now=NOW,
        )
        sid = row.id
        db.add(
            ResponseRow(
                session_id=sid,
                step_index=0,
                kind="item",
                response_ms=big,
                events=[],
                recorded_at=NOW,
            )
        )
    with Session(engine) as db:
        assert db.get(StudySession, sid).seed == big
        assert db.scalar(select(ResponseRow.response_ms)) == big


def test_failed_insert_message_has_no_state_or_answer_key(engine: Engine) -> None:
    with Session(engine) as db, db.begin():
        study = make_study(db)
        state = new_state()
        assert state.items[0].answer and state.items[0].prompt
        # A foreign key failure: the session points at a study row that does not exist.
        row_state = state.model_dump(mode="json")
        db.add(
            StudySession(
                id=repo.new_session_id(),
                study_pk=study.id + 1000,
                study_id="x",
                token_hash="secret-token-hash",
                participant_id="p",
                experiment_id="e",
                participant_type="human",
                cell_id="c",
                seed=1,
                revision=0,
                status="in_progress",
                state=row_state,
                created_at=NOW,
            )
        )
        with pytest.raises(IntegrityError) as info:
            db.flush()
    message = str(info.value)
    assert "secret-token-hash" not in message
    assert state.items[0].prompt not in message
    assert "answer" not in message.lower().replace("answer_", "")  # no answer-key field


def test_the_migrations_have_exactly_one_head(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two branches that each add the next migration would leave two heads, and
    `alembic upgrade head` would refuse to run at startup. Merge main, renumber one."""
    from alembic.script import ScriptDirectory

    cfg = alembic_config("sqlite://", monkeypatch)
    cfg.set_main_option("script_location", str(ROOT / "api" / "migrations"))
    assert len(ScriptDirectory.from_config(cfg).get_heads()) == 1
