"""arq worker — runs pipeline jobs from a Redis queue.

Usage::

    uv run arq app.ingestion.arq_worker.WorkerSettings
"""

import asyncio
import logging
from datetime import UTC, date, datetime
from typing import Any, ClassVar

from arq.connections import RedisSettings
from sqlalchemy import select

from app.core.arq_config import REDIS_SETTINGS, JobContext
from app.core.enums import FileKey, JobStatus
from app.db.models.pipeline_job import PipelineJob
from app.db.session import async_session as async_session_factory
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository
from app.ingestion.downloader.service import DownloadService
from app.ingestion.downloader.session import NSESession
from app.ingestion.loaders.cm_eod import CmEodLoader
from app.ingestion.loaders.fo_eod import FoEodLoader
from app.ingestion.loaders.index_snapshot import IndexSnapshotLoader
from app.ingestion.loaders.participant_oi import ParticipantOiLoader
from app.ingestion.parsers.cm_bhavcopy import CmBhavcopyParser
from app.ingestion.parsers.fo_bhavcopy import FoBhavcopyParser
from app.ingestion.parsers.index_snapshot import IndexSnapshotParser
from app.ingestion.parsers.participant_oi import ParticipantOiParser
from app.ingestion.pipeline import IngestionPipeline, PipelineResult

logger = logging.getLogger(__name__)

_built_pipeline: IngestionPipeline | None = None


async def _build_pipeline() -> IngestionPipeline:
    """Build the pipeline once and cache it for the worker's lifetime."""
    global _built_pipeline
    if _built_pipeline is not None:
        return _built_pipeline

    nse_session = NSESession()
    _ = await nse_session.__aenter__()
    calendar = TradingCalendarRepository()
    download_service = DownloadService(session=nse_session, calendar=calendar)
    pipeline = IngestionPipeline(
        download_service=download_service,
        parsers={
            FileKey.CM_BHAVCOPY_UDIFF: CmBhavcopyParser(),
            FileKey.FO_BHAVCOPY_UDIFF: FoBhavcopyParser(),
            FileKey.FO_PARTICIPANT_OI: ParticipantOiParser(),
            FileKey.INDEX_SNAPSHOT: IndexSnapshotParser(),
        },
        loaders={
            FileKey.CM_BHAVCOPY_UDIFF: CmEodLoader(),
            FileKey.FO_BHAVCOPY_UDIFF: FoEodLoader(),
            FileKey.FO_PARTICIPANT_OI: ParticipantOiLoader(),
            FileKey.INDEX_SNAPSHOT: IndexSnapshotLoader(),
        },
    )
    _built_pipeline = pipeline
    return pipeline


async def startup(ctx: dict[str, Any]) -> None:
    """arq worker startup — stash the pipeline for job functions to use."""
    ctx["pipeline"] = await _build_pipeline()


async def shutdown(ctx: dict[str, Any]) -> None:  # pyright: ignore[reportUnusedParameter]
    """arq worker shutdown — no per-worker cleanup needed."""


async def run_pipeline_job(
    ctx: dict[str, Any], trade_date: str, job_id: str
) -> dict[str, Any]:
    """Execute the pipeline for one trading date.

    Called by arq when a job is dequeued.  ``ctx`` is the worker context
    (set by ``startup``).
    """
    dt = date.fromisoformat(trade_date)
    job_ctx = JobContext(ctx)
    pipeline: IngestionPipeline = ctx["pipeline"]
    result: PipelineResult | None = None

    async with async_session_factory() as session:
        try:
            async with session.begin():
                await _set_job_status(
                    session, job_id, JobStatus.RUNNING, started_at=datetime.now(UTC)
                )
                await job_ctx.publish_status("RUNNING", trade_date=trade_date)

                result = await pipeline.run(dt, session=session, ctx=job_ctx)

                if result and result.all_succeeded:
                    await _set_job_status(
                        session, job_id, JobStatus.COMPLETED, finished_at=datetime.now(UTC)
                    )
                    await job_ctx.publish_status("COMPLETED", trade_date=trade_date)
                else:
                    first_error = (
                        next((f.error for f in result.files if f.error), None)
                        if result
                        else None
                    )
                    await _set_job_status(
                        session,
                        job_id,
                        JobStatus.FAILED,
                        error_message=first_error,
                        finished_at=datetime.now(UTC),
                    )
                    await job_ctx.publish_status(
                        "FAILED", trade_date=trade_date, error=first_error
                    )

        except asyncio.CancelledError:
            # session.begin() already rolled back; autobegin for cancellation
            await _set_job_status(
                session, job_id, JobStatus.CANCELLED, finished_at=datetime.now(UTC)
            )
            await session.commit()
            await job_ctx.publish_status("CANCELLED", trade_date=trade_date)
            # Re-raise so arq knows the job was cancelled and can retry.
            raise

    return {
        "job_id": job_id,
        "trade_date": trade_date,
    }


async def _set_job_status(
    session: object,
    job_id: str,
    status: JobStatus,
    error_message: str | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
) -> None:
    """Update a ``PipelineJob`` status in the database."""
    import uuid

    # We need a raw session for this lookup outside a transaction context.
    # The session factories we use are AsyncSession; the arq worker
    # creates its own.
    from sqlalchemy.ext.asyncio import AsyncSession

    async_session = session
    if not isinstance(async_session, AsyncSession):
        return

    result = await async_session.execute(
        select(PipelineJob).where(PipelineJob.id == uuid.UUID(job_id))
    )
    job = result.scalar_one_or_none()
    if job is None:
        logger.warning("PipelineJob %s not found in DB", job_id)
        return

    job.status = status
    if error_message is not None:
        job.error_message = error_message
    if started_at is not None:
        job.started_at = started_at
    if finished_at is not None:
        job.finished_at = finished_at
    await async_session.flush()


class WorkerSettings:
    functions: ClassVar = [run_pipeline_job]
    redis_settings: RedisSettings = REDIS_SETTINGS
    on_startup = startup
    on_shutdown = shutdown
    max_jobs: int = 8
    allow_abort_jobs: bool = True
    job_timeout: int = 600
    keep_result: int = 3600
