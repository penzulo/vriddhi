"""add DOWNLOADING, PARSING, LOADING to ingest_status_enum

Revision ID: b112daab69d6
Revises: 410bffdb01a0
Create Date: 2026-07-06 18:06:22.416611

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b112daab69d6"
down_revision: str | Sequence[str] | None = "410bffdb01a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE ingest_status_enum ADD VALUE IF NOT EXISTS 'DOWNLOADING'")
    op.execute("ALTER TYPE ingest_status_enum ADD VALUE IF NOT EXISTS 'PARSING'")
    op.execute("ALTER TYPE ingest_status_enum ADD VALUE IF NOT EXISTS 'LOADING'")


def downgrade() -> None:
    # PostgreSQL does not support removing values from an enum without
    # creating a new type and migrating all columns — the extra values
    # are harmless and simply unused after a downgrade.
    pass
