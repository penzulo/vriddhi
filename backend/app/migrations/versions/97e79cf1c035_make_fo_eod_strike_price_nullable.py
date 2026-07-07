"""make fo_eod strike_price nullable

Revision ID: 97e79cf1c035
Revises: ec13e27a70ef
Create Date: 2026-07-07 10:47:10.829680

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "97e79cf1c035"
down_revision: str | Sequence[str] | None = "ec13e27a70ef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("fo_eod", "strike_price", nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("fo_eod", "strike_price", nullable=False)
