"""Database tables (SQLAlchemy 2 typed declarative models).

Five tables:

* `studies`: one row per (study_id, config hash), with a snapshot of the config.
* `assignment_counters`: how many sessions each study row has allocated so far.
* `shared_dataset_loads`: which study versions already have their shared demo dataset loaded.
* `sessions`: one row per participant session. The engine's whole frozen `SessionState` is
  stored as JSON (JSONB on Postgres) in `state`; the other columns copy what we need to
  query or constrain (status, revision, participant id, ...).
* `responses`: one normalised row per recorded response, so analysis can use plain SQL.

Timestamps are timezone-aware: SQLite forgets the zone, so `UTCDateTime` puts UTC back.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

ParticipantType = Literal["human", "human_demo", "bot", "llm_agent", "simulated"]
PARTICIPANT_TYPES: tuple[str, ...] = ("human", "human_demo", "bot", "llm_agent", "simulated")
# Written into the check constraint here and in migration 0005.
_TYPES_SQL = "participant_type IN ('human', 'human_demo', 'bot', 'llm_agent', 'simulated')"
SESSION_STATUSES: tuple[str, ...] = ("in_progress", "complete", "screened_out")

# JSON everywhere; JSONB (binary, indexable) on Postgres.
JsonType = JSON().with_variant(JSONB, "postgresql")


class UTCDateTime(TypeDecorator[datetime]):
    """A timezone-aware datetime that always comes back in UTC (also from SQLite)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("naive datetime: timestamps must be timezone-aware")
        return value.astimezone(UTC) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# The rows the one-session-per-participant rule applies to.
_HUMAN = text("participant_type IN ('human', 'human_demo')")


class Base(DeclarativeBase):
    pass


class Study(Base):
    __tablename__ = "studies"
    __table_args__ = (UniqueConstraint("study_id", "config_hash", name="uq_studies_id_hash"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    study_id: Mapped[str] = mapped_column(String(100), index=True)
    config_hash: Mapped[str] = mapped_column(String(64))
    config: Mapped[dict[str, Any]] = mapped_column(JsonType)
    problems_sha256: Mapped[str] = mapped_column(String(64))
    aid_library_sha256: Mapped[str] = mapped_column(String(64))
    worked_examples_sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    mode: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class AssignmentCounter(Base):
    __tablename__ = "assignment_counters"

    study_pk: Mapped[int] = mapped_column(ForeignKey("studies.id"), primary_key=True)
    # Sessions allocated so far; also the counter value the next session gets.
    allocated: Mapped[int] = mapped_column(Integer, default=0)


class SharedDatasetLoad(Base):
    """One row per study version whose shared demo dataset has been loaded (or is being loaded).

    The primary key is the guard against loading it twice: a process claims a study by
    inserting its row in the same transaction that inserts the dataset, so two processes
    cannot both do it, and a failed load leaves no row (api/demo_dataset.py)."""

    __tablename__ = "shared_dataset_loads"

    study_pk: Mapped[int] = mapped_column(ForeignKey("studies.id"), primary_key=True)
    loaded_at: Mapped[datetime] = mapped_column(UTCDateTime)


class StudySession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint(_TYPES_SQL, name="ck_sessions_participant_type"),
        CheckConstraint(
            "status IN ('in_progress', 'complete', 'screened_out')", name="ck_sessions_status"
        ),
        # One session per participant id per study, for people (not bots or agents).
        # A partial unique index: only rows matching the condition are compared.
        Index(
            "uq_sessions_human_participant",
            "study_id",
            "participant_id",
            unique=True,
            sqlite_where=_HUMAN,
            postgresql_where=_HUMAN,
        ),
    )

    id: Mapped[str] = mapped_column(
        String(32),
        primary_key=True,
        info={"description": "Session id: random, not guessable; joins the three files."},
    )  # random, not guessable
    study_pk: Mapped[int] = mapped_column(ForeignKey("studies.id"), index=True)
    # Copied from the study row so the unique index above can name it directly.
    study_id: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 hex
    participant_id: Mapped[str] = mapped_column(
        String(200),
        info={
            "description": (
                "Participant id as given in the study link (a platform id for live "
                "studies); bots and agents use their own labels."
            )
        },
    )
    experiment_id: Mapped[str] = mapped_column(
        String(200),
        info={
            "description": (
                "Experiment id from the study link; empty or a default when the link had none."
            )
        },
    )
    study_key: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
        info={
            "description": (
                "Study key from the study link, as given; empty if the link had none or the "
                "session started before the key was stored. It is part of the link the "
                "participant sees, so it is not a secret and is not used to let anyone in."
            )
        },
    )
    participant_type: Mapped[str] = mapped_column(
        String(20),
        info={
            "description": (
                "Who took the session: human, human_demo (a demo visitor; the shared "
                "demo dataset also stores its undeclared bots as human_demo, see "
                "shared_dataset), bot (a scripted bot), llm_agent or simulated. Analyse "
                "each type on its own; never pool them."
            )
        },
    )
    cell_id: Mapped[str] = mapped_column(
        String(100), info={"description": "Counterbalancing cell the session was assigned."}
    )
    seed: Mapped[int] = mapped_column(
        BigInteger,
        info={"description": "Seed that produced the session's selection of items and aids."},
    )
    demo_chosen: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        info={
            "description": (
                "True when a demo visitor chose their own condition, so it was not "
                "randomised; always excluded."
            )
        },
    )
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        String(20), info={"description": "in_progress, complete or screened_out."}
    )
    state: Mapped[dict[str, Any]] = mapped_column(JsonType)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, info={"description": "When the session started (UTC)."}
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime,
        default=None,
        info={"description": "When the session ended (UTC); empty while in progress."},
    )
    # The commit of the code that started the session (for provenance); null if unknown.
    git_commit: Mapped[str | None] = mapped_column(
        String(100),
        default=None,
        info={"description": "Commit of the code that started the session; empty if unknown."},
    )
    # Provenance of a language-model session: provider, model, base URL host, settings, and
    # whether the run was recorded earlier. Never a key (api/routes_agent.py validates it).
    agent_info: Mapped[dict[str, Any] | None] = mapped_column(
        JsonType,
        default=None,
        info={
            "description": (
                "Language-model sessions only: provider, model, host of the endpoint, "
                "temperature, token cap per call, prompt version and whether the run was "
                "recorded earlier. Empty for people and scripted bots. Never holds a key."
            )
        },
    )
    # True for the sessions of the shared demo dataset (`cli demo-dataset` marks them). The
    # demo cleanup never deletes them, even the undeclared bots stored as `human_demo`.
    shared_dataset: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        info={
            "description": (
                "True for sessions of the shared demo dataset (simulated people and bot "
                "runs produced through the real API)."
            )
        },
    )


class ResponseRow(Base):
    __tablename__ = "responses"
    __table_args__ = (UniqueConstraint("session_id", "step_index", name="uq_responses_step"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    step_index: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(30))
    item_id: Mapped[str | None] = mapped_column(String(100), default=None)
    block_index: Mapped[int | None] = mapped_column(Integer, default=None)
    task_type: Mapped[str | None] = mapped_column(String(50), default=None)
    aided: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # Source of the aid shown with the step (ai, human, generic, none); none if no aid was
    # shown. NULL means "recorded before aid sources existed" (rows older than migration
    # 0004). Code always sets a real value on new rows; there is no database default.
    aid_source: Mapped[str | None] = mapped_column(String(20), default=None)
    # Aid arm of the item's block (no_aid when it had no aid) in a study with aid arms. NULL for
    # studies without arms and for rows older than migration 0007.
    arm: Mapped[str | None] = mapped_column(String(50), default=None)
    chosen_option: Mapped[str | None] = mapped_column(String(100), default=None)
    correct: Mapped[bool | None] = mapped_column(Boolean, default=None)
    value: Mapped[str | None] = mapped_column(Text, default=None)
    comprehension: Mapped[dict[str, Any] | None] = mapped_column(JsonType, default=None)
    response_ms: Mapped[int | None] = mapped_column(BigInteger, default=None)
    clock_skew: Mapped[bool] = mapped_column(Boolean, default=False)
    is_practice: Mapped[bool] = mapped_column(Boolean, default=False)
    is_attention: Mapped[bool] = mapped_column(Boolean, default=False)
    scratch_text: Mapped[str | None] = mapped_column(Text, default=None)
    events: Mapped[list[dict[str, Any]]] = mapped_column(JsonType)
    events_dropped: Mapped[int] = mapped_column(Integer, default=0)
    honeypot: Mapped[str | None] = mapped_column(Text, default=None)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime)
