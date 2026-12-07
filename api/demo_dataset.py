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
import logging
import tempfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, insert, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from agents.harness import DEMO_CONFIGS, build_demo_dataset
from api.db import make_engine
from api.models import ResponseRow, SharedDatasetLoad, Study, StudySession

logger = logging.getLogger(__name__)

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


def _copy_study(source: Session, target: Session, source_pk: int, target_pk: int) -> int:
    """Copy one study's sessions and their responses; returns the number of sessions."""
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

    # Build both demo studies, as `cli demo-dataset` does: the server's session seeds come from
    # one stream across the studies, so building a single study would give different data.
    demo_configs = (
        tuple(
            name
            for name in settings.study_config_list
            if any(
                loaded.config.mode == "demo" and name.endswith(f"{sid}.yaml")
                for sid, loaded in studies.items()
            )
        )
        or DEMO_CONFIGS
    )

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
                        if src is None:
                            raise RuntimeError(f"built dataset has no study {sid} at this config")
                        loaded_counts[sid] = _copy_study(source, db, src.id, target_pk)
            finally:
                source_engine.dispose()
    return loaded_counts


def start_background_load(app) -> asyncio.Task | None:  # noqa: ANN001
    """Start the load in a thread, unless turned off. A failure is logged and never stops the
    API: the demo works without the dataset, and the next start tries again."""
    if not app.state.settings.load_demo_dataset:
        return None

    async def run() -> None:
        try:
            counts = await asyncio.to_thread(load_demo_dataset, app)
            if counts:
                logger.info("loaded the shared demo dataset: %s", counts)
        except Exception:
            logger.exception("loading the shared demo dataset failed")

    return asyncio.create_task(run())
