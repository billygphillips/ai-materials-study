"""Database access for studies, sessions and responses: plain functions, no web code.

Every function takes a SQLAlchemy `Session` and never commits: the caller owns the
transaction (`with Session(engine) as db, db.begin(): ...`). That way "allocate a counter
value, build the session and save it" can be one transaction, and a failure rolls back all
of it. Row locks (below) are held until the caller commits or rolls back.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.models import (
    PARTICIPANT_TYPES,
    AssignmentCounter,
    ResponseRow,
    Study,
    StudySession,
)
from engine.aids import aid_library_hashes, combined_aid_sha256
from engine.allowlist import allowlist_sha256, read_allowlist
from engine.config import StudyConfig, config_hash
from engine.state import Response, SessionState


class RepositoryError(Exception):
    """Base class for errors the API can turn into a clear message."""


class DuplicateParticipantError(RepositoryError):
    """This participant id already has a session in this study."""


class LegacySessionError(RepositoryError):
    """The stored session was frozen by an older version and cannot be converted."""


class StaleRevisionSaveError(RepositoryError):
    """The stored session changed since it was loaded (or was never stored)."""


# Tokens and ids ------------------------------------------------------------------------


def new_token() -> str:
    """A random URL-safe token (256 bits). Shown to the participant once, never stored."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """SHA-256 hex of a token: all that is stored. The token is random, so a fast hash is fine."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_session_id() -> str:
    """A random 128-bit session id, not sequential and not guessable."""
    return secrets.token_hex(16)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Studies and the assignment counter ----------------------------------------------------


# The one marker that stands in for a value that must not be stored or exported (the allowlist
# in the stored config, and the allowlist, study-wide code and comprehension answers in the
# export). Existing stored rows already hold this exact text, so it must not change.
WITHHELD = "[withheld]"


def stored_config(config: StudyConfig, allowlist_hash: str | None) -> dict[str, Any]:
    """The config as saved in `studies.config`: the allowlist (ids, or the path of its file) is
    replaced by a marker and the SHA-256 of the list is added, so the database never holds a
    participant id. The config hash is computed from the real config."""
    data = config.model_dump(mode="json")
    participants = data["participants"]
    if participants.get("allowlist") is not None:
        participants["allowlist"] = [WITHHELD]
    if participants.get("allowlist_file") is not None:
        participants["allowlist_file"] = WITHHELD
    if allowlist_hash is not None:
        participants["allowlist_sha256"] = allowlist_hash
    return data


def create_study(db: Session, config: StudyConfig, *, root: str | Path, now: datetime) -> Study:
    """Return the study row for this validated config, creating it (and its counter) if new.

    One row per (study_id, config hash): the same config again returns the existing row. The
    material files are read from `root` to store their hashes. Validate the config first
    (`engine.validate.validate_study`); this function does not.
    """
    digest = config_hash(config)
    root = Path(root)
    materials = config.materials
    stored = stored_config(config, allowlist_sha256(read_allowlist(config, root)))
    existing = _find_study(db, config.study_id, digest)
    if existing is not None:
        # The allowlist file is not in the config hash either: keep the hash of the list now
        # in force (a new object, so the change is saved).
        existing.config = stored
        # The config hash does not cover the material files, so a changed file (for example
        # the migrated aid library) leaves the row's file hashes stale: refresh them.
        existing.problems_sha256 = _sha256_file(root / materials.problems)
        existing.aid_library_sha256 = combined_aid_sha256(aid_library_hashes(config, root))
        existing.worked_examples_sha256 = (
            _sha256_file(root / materials.worked_examples) if materials.worked_examples else None
        )
        return existing
    study = Study(
        study_id=config.study_id,
        config_hash=digest,
        config=stored,
        problems_sha256=_sha256_file(root / materials.problems),
        aid_library_sha256=combined_aid_sha256(aid_library_hashes(config, root)),
        worked_examples_sha256=(
            _sha256_file(root / materials.worked_examples) if materials.worked_examples else None
        ),
        mode=config.mode,
        created_at=now,
    )
    try:
        # A savepoint, so losing a race with another process (unique violation) does not
        # poison the caller's transaction.
        with db.begin_nested():
            db.add(study)
            db.flush()
            db.add(AssignmentCounter(study_pk=study.id, allocated=0))
            db.flush()
    except IntegrityError:
        existing = _find_study(db, config.study_id, digest)
        if existing is None:
            raise
        return existing
    return study


def _find_study(db: Session, study_id: str, digest: str) -> Study | None:
    return db.scalar(select(Study).where(Study.study_id == study_id, Study.config_hash == digest))


def allocate_counter(db: Session, study: Study) -> int:
    """Return the next counter value (0 for the first session) and record it as taken.

    Everything happens in the caller's transaction, in one statement: `UPDATE ... SET
    allocated = allocated + 1 RETURNING allocated`. An UPDATE takes the write lock (a row
    lock on Postgres, the database write lock on SQLite), so two concurrent starts queue up
    and never get the same value. Write first, instead of read then write, is what keeps
    SQLite safe too: its transactions only start at the first write, so a read-first version
    could let two threads read the same number. SQLite still serialises all writers, so it
    is only for tests and a single process; Postgres is the real deployment. The lock is held
    until the caller commits, so keep the transaction short.
    """
    allocated = db.scalar(
        update(AssignmentCounter)
        .where(AssignmentCounter.study_pk == study.id)
        .values(allocated=AssignmentCounter.allocated + 1)
        .returning(AssignmentCounter.allocated)
    )
    if allocated is None:
        raise RepositoryError(f"study {study.study_id!r} has no assignment counter")
    return allocated - 1


# Sessions ------------------------------------------------------------------------------


def create_session(
    db: Session,
    study: Study,
    state: SessionState,
    *,
    participant_id: str,
    experiment_id: str,
    participant_type: str,
    now: datetime,
    git_commit: str | None = None,
    study_key: str | None = None,
    agent_info: dict | None = None,
) -> tuple[StudySession, str]:
    """Store a new session and return the row and its token (the only time it is available).

    Raises `DuplicateParticipantError` if a human participant id already has a session in this
    study. Bots and LLM agents may repeat an id. Responses already in `state` (normally none
    at the start) are stored too.
    """
    if participant_type not in PARTICIPANT_TYPES:
        raise ValueError(f"participant_type must be one of {PARTICIPANT_TYPES}")
    token = new_token()
    row = StudySession(
        id=new_session_id(),
        study_pk=study.id,
        study_id=study.study_id,
        token_hash=hash_token(token),
        participant_id=participant_id,
        experiment_id=experiment_id,
        study_key=study_key,
        participant_type=participant_type,
        cell_id=state.cell.id,
        seed=state.seed,
        demo_chosen=state.demo_chosen,
        revision=state.revision,
        status=state.status,
        state=state.model_dump(mode="json"),
        created_at=now,
        ended_at=state.ended_at,
        git_commit=git_commit,
        agent_info=agent_info,
    )
    try:
        with db.begin_nested():  # savepoint: a duplicate leaves the outer transaction usable
            db.add(row)
            db.flush()
    except IntegrityError as error:
        taken = db.scalar(
            select(StudySession.id).where(
                StudySession.study_id == study.study_id,
                StudySession.participant_id == participant_id,
                StudySession.participant_type.in_(("human", "human_demo")),
            )
        )
        if taken is not None and participant_type in ("human", "human_demo"):
            # Only human rows count, so another integrity error is not mislabelled.
            raise DuplicateParticipantError(
                f"participant {participant_id!r} already has a session in this study"
            ) from error
        raise
    _insert_new_responses(db, row.id, state.responses)
    return row, token


def count_sessions(db: Session, study_id: str, *, exclude_shared: bool = False) -> int:
    """How many sessions exist for this study id, across all config versions (for the cap).

    A demo copy passes `exclude_shared`: the shared demo dataset stays for good, so counting it
    would take room from the visitors the cap is for."""
    query = select(func.count()).select_from(StudySession).where(StudySession.study_id == study_id)
    if exclude_shared:
        query = query.where(StudySession.shared_dataset.is_(False))
    return db.scalar(query) or 0


def load_session_by_token(db: Session, token: str) -> StudySession | None:
    """The session for this token, or None for an unknown or malformed token."""
    wanted = hash_token(token)
    row = db.scalar(select(StudySession).where(StudySession.token_hash == wanted))
    # The lookup is an index equality on a hash; the explicit constant-time comparison is
    # belt and braces, so the check never depends on how the database compares strings.
    if row is None or not hmac.compare_digest(row.token_hash, wanted):
        return None
    return row


def session_state(row: StudySession) -> SessionState:
    """Rebuild the engine's frozen state from the stored JSON.

    Sessions frozen before the aid `source` field existed are converted here (only here: aid
    library files stay strict). Raises `LegacySessionError` if one cannot be converted.
    """
    return SessionState.model_validate(_convert_legacy_state(row.state))


def _convert_legacy_state(stored: dict) -> dict:
    """Old frozen aids had `author_type` and a run id in `source`; map them to the new fields.

    `author_type` ai or human becomes `source`; the old `source` becomes `source_run`. An
    aid with `mixed` or no author type has no honest new value, so the session is refused. Earlier
    responses get `aid_source` null (unknown).
    """
    aids = stored.get("aids") or []
    if not any("author_type" in a for a in aids):
        return stored
    # Earlier responses were recorded before aid sources existed: unknown (null), not "none".
    responses = [{**r, "aid_source": r.get("aid_source")} for r in stored.get("responses") or []]
    converted = []
    for aid in aids:
        if "author_type" not in aid:
            converted.append(aid)
            continue
        kind = aid.get("author_type")
        if kind not in ("ai", "human"):
            raise LegacySessionError("session created by an older version")
        new = {k: v for k, v in aid.items() if k != "author_type"}
        new["source_run"] = aid.get("source")
        new["source"] = kind
        converted.append(new)
    return {**stored, "aids": converted, "responses": responses}


def save_advanced_session(
    db: Session, session_id: str, state: SessionState, *, expected_revision: int
) -> None:
    """Store the state returned by `advance`, plus its new responses, in the caller's transaction.

    `expected_revision` is the revision of the state that was loaded and advanced. The update
    only applies `WHERE id = ? AND revision = ?` (optimistic concurrency): if someone else
    saved in between, no row matches and `StaleRevisionSaveError` is raised, nothing is
    written, and the caller should roll back. Only responses not yet stored (by step index)
    are inserted.
    """
    if state.revision <= expected_revision:
        raise ValueError("nothing to save: the state's revision did not advance")
    result = db.execute(
        update(StudySession)
        .where(StudySession.id == session_id, StudySession.revision == expected_revision)
        .values(
            state=state.model_dump(mode="json"),
            revision=state.revision,
            status=state.status,
            ended_at=state.ended_at,
        )
    )
    if result.rowcount != 1:  # type: ignore[attr-defined]
        raise StaleRevisionSaveError(
            f"session changed since revision {expected_revision} was loaded"
        )
    stored = set(
        db.scalars(select(ResponseRow.step_index).where(ResponseRow.session_id == session_id))
    )
    _insert_new_responses(db, session_id, state.responses, skip=stored)
    # The bulk UPDATE bypasses the identity map: drop loaded copies so the next read is fresh.
    db.expire_all()


def _insert_new_responses(
    db: Session, session_id: str, responses: tuple[Response, ...], skip: set[int] | None = None
) -> None:
    skip = skip or set()
    for r in responses:
        if r.step_index in skip:
            continue
        db.add(
            ResponseRow(
                session_id=session_id,
                step_index=r.step_index,
                kind=r.step_kind,
                item_id=r.item_id,
                block_index=r.block_index,
                task_type=r.task_type,
                aided=r.aided,
                aid_source=r.aid_source,
                arm=r.arm,
                chosen_option=r.chosen_option,
                correct=r.correct,
                value=r.value,
                comprehension=(
                    r.comprehension.model_dump(mode="json") if r.comprehension else None
                ),
                response_ms=r.response_ms,
                clock_skew=r.clock_skew,
                is_practice=r.is_practice,
                is_attention=r.is_attention,
                scratch_text=r.scratch_text,
                events=[e.model_dump(mode="json") for e in r.events],
                events_dropped=r.events_dropped,
                honeypot=r.honeypot,
                recorded_at=r.timestamp,
            )
        )
    db.flush()
