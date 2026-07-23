import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import IngestStatus
from app.db.base import Base


class DownloadAudit(Base):
    """
    One row per file per date — tracks the full download→parse→load lifecycle.

    Written at each pipeline stage so partial failures are observable.
    The backfill script uses this to resume interrupted runs.
    """

    __tablename__: Final = "ingestion_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pipeline_jobs.id", ondelete="SET NULL"), nullable=True
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    file_key: Mapped[str] = mapped_column(String(60), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[IngestStatus] = mapped_column(
        Enum(
            IngestStatus,
            name="ingest_status_enum",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    rows_downloaded: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    rows_inserted: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    rows_skipped: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    rows_rejected: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    download_seconds: Mapped[Decimal | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    parse_seconds: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    load_seconds: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        Index("ix_ingestion_log_date_file_key", "trade_date", "file_key"),
        Index("ix_ingestion_log_date_brin", "trade_date", postgresql_using="brin"),
    )

    def __repr__(self) -> str:
        return (
            f"<DownloadAudit {self.trade_date} {self.file_key} [{self.status.value}]>"
        )
