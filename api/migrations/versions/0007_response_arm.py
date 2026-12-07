"""responses.arm

The aid arm (a name from the study config, or no_aid) of the block each item response
belongs to, for studies that compare several aids.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-07 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable on purpose: studies without aid arms, and rows written before this migration,
    # keep NULL. There is no default.
    op.add_column("responses", sa.Column("arm", sa.String(length=50), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("responses") as batch:
        batch.drop_column("arm")
