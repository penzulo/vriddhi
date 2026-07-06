"""add server_default to cm_eod.delivery_qty

Revision ID: a82070d966c7
Revises: b112daab69d6
Create Date: 2026-07-06 18:38:35.226818
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a82070d966c7"
down_revision: str | Sequence[str] | None = "b112daab69d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE cm_eod ALTER COLUMN delivery_qty SET DEFAULT 0"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE cm_eod ALTER COLUMN delivery_qty DROP DEFAULT"
    )
