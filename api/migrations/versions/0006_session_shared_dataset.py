"""mark the sessions of the shared demo dataset

The demo cleanup (api/cleanup.py) deletes old demo-visitor sessions. The shared demo dataset
holds some sessions labelled `human_demo` too (the undeclared bots), so the dataset's rows are
marked `shared_dataset = true` and are never deleted. Existing rows get false.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-07 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "sessions",
        sa.Column("shared_dataset", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("sessions") as batch:
        batch.drop_column("shared_dataset")
