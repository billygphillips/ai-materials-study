"""allow the participant type 'simulated'

Simulated participants (analysis/simulate.py) can be stored, labelled `simulated`, for the
shared demo dataset. Only the check constraint on sessions.participant_type changes.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07 15:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_sessions_participant_type"
OLD = "participant_type IN ('human', 'human_demo', 'bot', 'llm_agent')"
NEW = "participant_type IN ('human', 'human_demo', 'bot', 'llm_agent', 'simulated')"


def _swap(new: str) -> None:
    # batch mode: SQLite cannot alter a constraint, so Alembic rebuilds the table there.
    with op.batch_alter_table("sessions") as batch:
        batch.drop_constraint(NAME, type_="check")
        batch.create_check_constraint(NAME, new)


def upgrade() -> None:
    """Upgrade schema."""
    _swap(NEW)


def downgrade() -> None:
    """Downgrade schema (fails if 'simulated' rows exist: delete them first)."""
    _swap(OLD)
