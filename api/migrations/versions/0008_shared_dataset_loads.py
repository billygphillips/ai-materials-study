"""a marker row per study version for the shared demo dataset load

The API loads the shared demo dataset at startup on a demo copy (api/demo_dataset.py). The
primary key of this table is the database-level guard that stops two starts (a restart, or
several processes at once) from loading it twice.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-07 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "shared_dataset_loads",
        sa.Column("study_pk", sa.Integer(), sa.ForeignKey("studies.id"), primary_key=True),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("shared_dataset_loads")
