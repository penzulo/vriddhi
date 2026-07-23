import uuid
from datetime import date, datetime
from typing import Final

from sqlalchemy import Date, DateTime, Enum, Integer, Text, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import JobStatus
from app.db.base import Base


class PipelineJob(Base):
    """One row per pipeline trigger — tracks lifecycle from PENDING to terminal."""

    __tablename__: Final = "pipeline_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus,
            name="job_status_enum",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        server_default=text("'PENDING'"),
    )
    file_keys_done: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    file_keys_total: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("4")
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return f"<PipelineJob {self.id} [{self.status.value}]>"
