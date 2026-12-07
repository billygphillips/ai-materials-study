"""Deleting old demo data (issue #54).

On a demo copy, a visitor's session is deleted 24 hours after it started, with its answers and
browser events (the events are stored inside the response rows). The rules, all in one query:

* only sessions labelled `human_demo` (a person trying the demo);
* only in studies whose mode is `demo`: a `live` study is never touched;
* never the shared demo dataset (`shared_dataset` is true), which is built by
  `cli demo-dataset` and must stay for every visitor;
* only sessions older than the retention time, whether finished or not.

When it runs: once when the API starts and then every `DEMO_CLEANUP_INTERVAL_MINUTES` while the
app runs, by a background task (see `api/main.py`). That is simpler than a check before each
session start, adds no work to a visitor's request, and is safe with several requests or
several API processes: a delete of rows that are already gone changes nothing.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from api.models import ResponseRow, Study, StudySession

logger = logging.getLogger(__name__)

# The sentence in the demo consent and debrief (engine/step_text.py) says 24 hours: change both.
DEMO_RETENTION = timedelta(hours=24)

_CHUNK = 500  # ids per DELETE, under SQLite's limit on bound values


@dataclass(frozen=True)
class CleanupResult:
    sessions: int
    responses: int
    events: int
    dry_run: bool


def expired_demo_session_ids(db: Session, *, now: datetime) -> list[str]:
    """Ids of the demo-visitor sessions older than the retention time."""
    cutoff = now - DEMO_RETENTION
    return list(
        db.scalars(
            select(StudySession.id)
            .join(Study, Study.id == StudySession.study_pk)
            .where(
                Study.mode == "demo",
                StudySession.participant_type == "human_demo",
                StudySession.shared_dataset.is_(False),
                StudySession.created_at < cutoff,
            )
        )
    )


def delete_expired_demo_sessions(
    db: Session, *, now: datetime, dry_run: bool = False
) -> CleanupResult:
    """Delete (or, with `dry_run`, only count) the expired demo sessions in the caller's
    transaction. The assignment counter is left alone (see docs/data_governance.md)."""
    # Sorted, so every process takes row locks in the same order (no lock-order deadlocks).
    ids = sorted(expired_demo_session_ids(db, now=now))
    sessions = responses = events = 0
    for start in range(0, len(ids), _CHUNK):
        chunk = ids[start : start + _CHUNK]
        if dry_run:
            sessions += len(chunk)
            for stored in db.scalars(
                select(ResponseRow.events).where(ResponseRow.session_id.in_(chunk))
            ):
                responses += 1
                events += len(stored or [])
        else:
            # Responses first: they point at the session (foreign key). RETURNING gives the
            # rows this call really deleted, so concurrent runs do not over-report.
            for stored in db.scalars(
                delete(ResponseRow)
                .where(ResponseRow.session_id.in_(chunk))
                .returning(ResponseRow.events)
            ):
                responses += 1
                events += len(stored or [])
            result = db.execute(delete(StudySession).where(StudySession.id.in_(chunk)))
            sessions += result.rowcount  # type: ignore[attr-defined]
    return CleanupResult(sessions=sessions, responses=responses, events=events, dry_run=dry_run)


def cleanup_demo_data(engine: Engine, *, now: datetime, dry_run: bool = False) -> CleanupResult:
    """One cleanup in its own transaction (all or nothing)."""
    with Session(engine) as db, db.begin():
        return delete_expired_demo_sessions(db, now=now, dry_run=dry_run)


async def cleanup_loop(app, interval_seconds: float) -> None:  # noqa: ANN001
    """Clean up now, then again every interval, until cancelled. A failure is logged and the
    loop carries on: a database that was briefly away must not stop the cleanup for good."""
    while True:
        try:
            result = await asyncio.to_thread(
                cleanup_demo_data, app.state.engine, now=app.state.clock()
            )
            if result.sessions:
                logger.info(
                    "demo cleanup deleted %d sessions, %d responses, %d events",
                    result.sessions,
                    result.responses,
                    result.events,
                )
        except Exception:
            logger.exception("demo cleanup failed")
        await asyncio.sleep(interval_seconds)
