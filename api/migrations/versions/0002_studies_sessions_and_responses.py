"""studies, sessions and responses

Tables: studies, assignment_counters, sessions, responses (see api/models.py).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06 17:19:07.393400

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# JSON everywhere; JSONB (binary, indexable) on Postgres. Same as api/models.py.
JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "studies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("study_id", sa.String(length=100), nullable=False),
        sa.Column("config_hash", sa.String(length=64), nullable=False),
        sa.Column("config", JSON_TYPE, nullable=False),
        sa.Column("problems_sha256", sa.String(length=64), nullable=False),
        sa.Column("aid_library_sha256", sa.String(length=64), nullable=False),
        sa.Column("worked_examples_sha256", sa.String(length=64), nullable=True),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "config_hash", name="uq_studies_id_hash"),
    )
    op.create_index(op.f("ix_studies_study_id"), "studies", ["study_id"], unique=False)
    op.create_table(
        "assignment_counters",
        sa.Column("study_pk", sa.Integer(), nullable=False),
        sa.Column("allocated", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["study_pk"],
            ["studies.id"],
        ),
        sa.PrimaryKeyConstraint("study_pk"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("study_pk", sa.Integer(), nullable=False),
        sa.Column("study_id", sa.String(length=100), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("participant_id", sa.String(length=200), nullable=False),
        sa.Column("experiment_id", sa.String(length=200), nullable=False),
        sa.Column("participant_type", sa.String(length=20), nullable=False),
        sa.Column("cell_id", sa.String(length=100), nullable=False),
        sa.Column("seed", sa.BigInteger(), nullable=False),
        sa.Column("demo_chosen", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("state", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "participant_type IN ('human', 'human_demo', 'bot', 'llm_agent')",
            name="ck_sessions_participant_type",
        ),
        sa.CheckConstraint(
            "status IN ('in_progress', 'complete', 'screened_out')", name="ck_sessions_status"
        ),
        sa.ForeignKeyConstraint(
            ["study_pk"],
            ["studies.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_sessions_study_pk"), "sessions", ["study_pk"], unique=False)
    op.create_index(
        "uq_sessions_human_participant",
        "sessions",
        ["study_id", "participant_id"],
        unique=True,
        sqlite_where=sa.text("participant_type IN ('human', 'human_demo')"),
        postgresql_where=sa.text("participant_type IN ('human', 'human_demo')"),
    )
    op.create_table(
        "responses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("item_id", sa.String(length=100), nullable=True),
        sa.Column("block_index", sa.Integer(), nullable=True),
        sa.Column("task_type", sa.String(length=50), nullable=True),
        sa.Column("aided", sa.Boolean(), nullable=True),
        sa.Column("chosen_option", sa.String(length=100), nullable=True),
        sa.Column("correct", sa.Boolean(), nullable=True),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("comprehension", JSON_TYPE, nullable=True),
        sa.Column("response_ms", sa.BigInteger(), nullable=True),
        sa.Column("clock_skew", sa.Boolean(), nullable=False),
        sa.Column("is_practice", sa.Boolean(), nullable=False),
        sa.Column("is_attention", sa.Boolean(), nullable=False),
        sa.Column("scratch_text", sa.Text(), nullable=True),
        sa.Column("events", JSON_TYPE, nullable=False),
        sa.Column("events_dropped", sa.Integer(), nullable=False),
        sa.Column("honeypot", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "step_index", name="uq_responses_step"),
    )
    op.create_index(op.f("ix_responses_session_id"), "responses", ["session_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_responses_session_id"), table_name="responses")
    op.drop_table("responses")
    op.drop_index(
        "uq_sessions_human_participant",
        table_name="sessions",
        sqlite_where=sa.text("participant_type IN ('human', 'human_demo')"),
        postgresql_where=sa.text("participant_type IN ('human', 'human_demo')"),
    )
    op.drop_index(op.f("ix_sessions_study_pk"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("assignment_counters")
    op.drop_index(op.f("ix_studies_study_id"), table_name="studies")
    op.drop_table("studies")
