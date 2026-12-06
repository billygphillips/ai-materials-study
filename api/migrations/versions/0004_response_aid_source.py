"""responses.aid_source

The source (ai, human, generic, none) of the aid shown with each response.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable on purpose: rows written before this migration keep NULL, meaning "recorded
    # before aid sources existed". No default, so the code must always set a real value.
    op.add_column("responses", sa.Column("aid_source", sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("responses", "aid_source")
