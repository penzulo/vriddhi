"""make fo_eod expiry_date nullable

Revision ID: cafc188b2205
Revises: 97e79cf1c035
Create Date: 2026-07-07 11:19:46.057925

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "cafc188b2205"
down_revision: str | Sequence[str] | None = "97e79cf1c035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("fo_eod", "expiry_date", existing_type=sa.DATE(), nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("fo_eod", "expiry_date", existing_type=sa.DATE(), nullable=False)
