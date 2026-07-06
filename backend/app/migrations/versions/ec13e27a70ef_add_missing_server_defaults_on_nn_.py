"""add missing server_defaults on NOT NULL columns without defaults

Revision ID: ec13e27a70ef
Revises: a82070d966c7
Create Date: 2026-07-06 18:40:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "ec13e27a70ef"
down_revision: str | Sequence[str] | None = "a82070d966c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # cm_eod — boolean flags
    op.execute("ALTER TABLE cm_eod ALTER COLUMN has_bulk_deal SET DEFAULT false")
    op.execute("ALTER TABLE cm_eod ALTER COLUMN has_block_deal SET DEFAULT false")
    op.execute("ALTER TABLE cm_eod ALTER COLUMN has_short_selling SET DEFAULT false")

    # fo_eod — boolean flag
    op.execute("ALTER TABLE fo_eod ALTER COLUMN is_in_ban SET DEFAULT false")

    # fo_participant_oi — bigint counters
    for col in (
        "future_long",
        "future_short",
        "option_call_long",
        "option_call_short",
        "option_put_long",
        "option_put_short",
        "total_long",
        "total_short",
    ):
        op.execute(
            f"ALTER TABLE fo_participant_oi ALTER COLUMN {col} SET DEFAULT 0"
        )

    # ingestion_log — int / bigint counters
    op.execute(
        "ALTER TABLE ingestion_log ALTER COLUMN rows_downloaded SET DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE ingestion_log ALTER COLUMN rows_inserted SET DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE ingestion_log ALTER COLUMN rows_skipped SET DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE ingestion_log ALTER COLUMN rows_rejected SET DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE ingestion_log ALTER COLUMN file_size_bytes SET DEFAULT 0"
    )


def downgrade() -> None:
    for col in (
        "has_bulk_deal",
        "has_block_deal",
        "has_short_selling",
    ):
        op.execute(
            f"ALTER TABLE cm_eod ALTER COLUMN {col} DROP DEFAULT"
        )

    op.execute("ALTER TABLE fo_eod ALTER COLUMN is_in_ban DROP DEFAULT")

    for col in (
        "future_long",
        "future_short",
        "option_call_long",
        "option_call_short",
        "option_put_long",
        "option_put_short",
        "total_long",
        "total_short",
    ):
        op.execute(
            f"ALTER TABLE fo_participant_oi ALTER COLUMN {col} DROP DEFAULT"
        )

    for col in (
        "rows_downloaded",
        "rows_inserted",
        "rows_skipped",
        "rows_rejected",
        "file_size_bytes",
    ):
        op.execute(
            f"ALTER TABLE ingestion_log ALTER COLUMN {col} DROP DEFAULT"
        )
