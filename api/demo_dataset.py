"""Loading the shared demo dataset into the database at startup (issue #123).

On a demo copy the dashboard's Data and Export sections show only the shared demo dataset
(simulated people and labelled bots, `shared_dataset` true). `cli demo-dataset` builds it into
a new SQLite file; this module does the same build (`agents.harness.build_demo_dataset`, same
generator, same seed) into a temporary SQLite file and copies the rows into the real database
for each `mode: demo` study that has none yet. Live studies are never touched.

Safe to repeat and to run in several processes. A process first claims a study by inserting its
row in `shared_dataset_loads` (primary key: the study row, which is one config version), in the
same transaction that inserts the sessions. A second process inserting the same key waits for
the first to finish and then finds the row already there, so it loads nothing; a load that fails
rolls back with its claim, so the next start tries again.

The build takes seconds of CPU, so the API runs it in a background thread after it has started
accepting requests (`start_background_load`), and the health checks keep answering.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, delete, insert, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from api.db import make_engine
from api.models import ResponseRow, SharedDatasetLoad, Study, StudySession
from api.startup import DatabaseUnavailableError, wait_for_database
from engine.config import load_config

logger = logging.getLogger(__name__)

LOAD_TRIES = 3  # a load that loses the database is tried again after waiting for it
_BATCH = 25  # sessions copied per insert: bounds memory (each holds its frozen state)


def _has_dataset(db: Session, study_pk: int) -> bool:
    marked = db.scalar(
        select(SharedDatasetLoad.study_pk).where(SharedDatasetLoad.study_pk == study_pk)
    )
    shared = db.scalar(
        select(StudySession.id)
        .where(StudySession.study_pk == study_pk, StudySession.shared_dataset.is_(True))
        .limit(1)
    )
    return marked is not None or shared is not None


def _claim(db: Session, study_pk: int, now: datetime) -> bool:
    """Insert the study's marker row; False if another process already has. On Postgres a
    concurrent claim waits here until the other transaction ends."""
    dialect = db.get_bind().dialect.name
    maker = postgresql.insert if dialect == "postgresql" else sqlite.insert
    result = db.execute(
        maker(SharedDatasetLoad)
        .values(study_pk=study_pk, loaded_at=now)
        .on_conflict_do_nothing(index_elements=["study_pk"])
        .returning(SharedDatasetLoad.study_pk)
    )
    return result.scalar() is not None


def _drop_old_versions(db: Session, study_id: str, keep_pk: int) -> None:
    """Delete the shared dataset (sessions, their responses and events, marker rows) that other
    config versions of this study hold. One dataset per study id: the old one would otherwise
    pile up, and its fixed participant ids would collide with the new one (the unique index
    on human participants spans every config version)."""
    other_pks = select(Study.id).where(Study.study_id == study_id, Study.id != keep_pk)
    old = select(StudySession.id).where(
        StudySession.study_pk.in_(other_pks), StudySession.shared_dataset.is_(True)
    )
    db.execute(delete(ResponseRow).where(ResponseRow.session_id.in_(old)))
    db.execute(
        delete(StudySession).where(
            StudySession.study_pk.in_(other_pks), StudySession.shared_dataset.is_(True)
        )
    )
    db.execute(delete(SharedDatasetLoad).where(SharedDatasetLoad.study_pk.in_(other_pks)))


def _copy_study(
    source: Session, target: Session, source_pk: int, target_pk: int, study_id: str
) -> int:
    """Copy one study's sessions and their responses; returns the number of sessions.

    A visitor may already have typed an id the dataset uses (the unique index would refuse the
    row and fail the whole load): the dataset's copy then gets a suffix."""
    taken = set(
        target.scalars(select(StudySession.participant_id).where(StudySession.study_id == study_id))
    )
    session_cols = [c.name for c in StudySession.__table__.columns]
    response_cols = [c.name for c in ResponseRow.__table__.columns if c.name != "id"]
    ids = list(
        source.scalars(
            select(StudySession.id)
            .where(StudySession.study_pk == source_pk)
            .order_by(StudySession.created_at, StudySession.id)
        )
    )
    for start in range(0, len(ids), _BATCH):
        chunk = ids[start : start + _BATCH]
        rows = source.execute(select(StudySession).where(StudySession.id.in_(chunk))).scalars()
        batch = []
        for row in rows:
            values = {name: getattr(row, name) for name in session_cols}
            values["study_pk"] = target_pk
            if values["participant_id"] in taken:
                values["participant_id"] = f"{values['participant_id']}-dataset"
            values["shared_dataset"] = True
            batch.append(values)
        target.execute(insert(StudySession), batch)
        responses = source.scalars(
            select(ResponseRow)
            .where(ResponseRow.session_id.in_(chunk))
            .order_by(ResponseRow.session_id, ResponseRow.step_index)
        )
        values_list = [{name: getattr(r, name) for name in response_cols} for r in responses]
        if values_list:
            target.execute(insert(ResponseRow), values_list)
        source.expunge_all()
    return len(ids)


def load_demo_dataset(app) -> dict[str, int]:  # noqa: ANN001
    """Load the shared demo dataset for each demo study that lacks it. Returns the number of
    sessions loaded per study id (empty when there was nothing to do). Blocking and heavy:
    call it from a thread."""
    engine: Engine = app.state.engine
    settings = app.state.settings
    studies = app.state.studies
    now = app.state.clock()

    with Session(engine) as db:
        needed = {
            sid: loaded.study_pk
            for sid, loaded in studies.items()
            if loaded.config.mode == "demo" and not _has_dataset(db, loaded.study_pk)
        }
    if not needed:
        return {}

    # Build every demo config, as `cli demo-dataset` does: the server's session seeds come from
    # one stream across the studies, so building a single study would give different data.
    # Found from the config files this deployment loads, whatever they are called.
    demo_configs = tuple(
        name
        for name in settings.study_config_list
        if load_config(Path(settings.study_root) / name)[0].mode == "demo"
    )
    # Imported here: the builder pulls in the test client, which a start with nothing to load
    # (or the load turned off) never needs.
    from agents.harness import build_demo_dataset

    loaded_counts: dict[str, int] = {}
    with Session(engine) as db, db.begin():
        claimed = {sid: pk for sid, pk in needed.items() if _claim(db, pk, now)}
        if not claimed:
            return {}
        with tempfile.TemporaryDirectory(prefix="ams-demo-dataset-") as tmp:
            url = f"sqlite:///{Path(tmp) / 'dataset.db'}"
            build_demo_dataset(url, configs=demo_configs, study_root=settings.study_root)
            source_engine = make_engine(url)
            try:
                with Session(source_engine) as source:
                    for sid, target_pk in claimed.items():
                        src = source.scalar(
                            select(Study).where(
                                Study.study_id == sid,
                                Study.config_hash == db.get(Study, target_pk).config_hash,  # type: ignore[union-attr]
                            )
                        )
                        _drop_old_versions(db, sid, target_pk)
                        if src is None:
                            raise RuntimeError(f"built dataset has no study {sid} at this config")
                        loaded_counts[sid] = _copy_study(source, db, src.id, target_pk, sid)
            finally:
                source_engine.dispose()
    return loaded_counts


async def _in_daemon_thread(function, *args):  # noqa: ANN001, ANN002, ANN202
    """Run a blocking function on a daemon thread and wait for it without blocking the loop.

    `asyncio.to_thread` uses the loop's pool, whose threads Python waits for when the process
    exits: a stop during the 25 s load kept the container alive until the platform killed it
    (exit 137). A daemon thread does not hold the exit back; an unfinished load is one open
    transaction, which the database rolls back when the connection goes (all or nothing)."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future = loop.create_future()

    def deliver(setter, value) -> None:  # noqa: ANN001
        if not future.done():
            setter(value)

    def run() -> None:
        try:
            result = function(*args)
        except BaseException as exc:  # handed to the awaiting task
            outcome = (future.set_exception, exc)
        else:
            outcome = (future.set_result, result)
        with contextlib.suppress(RuntimeError):  # the loop is already closed (process stopping)
            loop.call_soon_threadsafe(deliver, *outcome)

    threading.Thread(target=run, name="demo-dataset-load", daemon=True).start()
    return await future


def start_background_load(app) -> asyncio.Task | None:  # noqa: ANN001
    """Start the load in a thread, unless turned off. A failure is logged and never stops the
    API: the demo works without the dataset, and the next start tries again."""
    if not app.state.settings.load_demo_dataset:
        return None

    async def run() -> None:
        # A database that goes away mid-load (a restart, a network blip) is waited for and the
        # load tried again, a few times; the load is all or nothing, so a retry starts clean.
        for attempt in range(1, LOAD_TRIES + 1):
            try:
                counts = await _in_daemon_thread(load_demo_dataset, app)
                if counts:
                    # A warning: the API's loggers show only warnings, and this must be in the log.
                    logger.warning(
                        "loaded the shared demo dataset (sessions per study): %s", counts
                    )
                return
            except OperationalError:
                logger.warning(
                    "loading the shared demo dataset lost the database (try %d of %d)",
                    attempt,
                    LOAD_TRIES,
                )
                if attempt == LOAD_TRIES:
                    logger.error("loading the shared demo dataset failed: database unavailable")
                    return
                try:
                    await _in_daemon_thread(
                        wait_for_database, app.state.engine, app.state.settings.db_wait_seconds
                    )
                except DatabaseUnavailableError:
                    logger.error("loading the shared demo dataset failed: database unavailable")
                    return
            except Exception:
                logger.exception("loading the shared demo dataset failed")
                return

    return asyncio.create_task(run())
