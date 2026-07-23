import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import ArqPoolDep, CalendarDep, PaginationDep, RedisDep, SessionDep
from app.api.schemas.common import PaginatedResponse
from app.api.schemas.pipeline import (
    PipelineJobRow,
    PipelineStatusRow,
    PipelineTriggerRangeRequest,
    PipelineTriggerRangeResponse,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
)
from app.core.config import settings
from app.core.enums import IngestStatus, JobStatus
from app.db.models.download_audit import DownloadAudit
from app.db.models.pipeline_job import PipelineJob
from app.db.models.trading_day import TradingDay
from app.ingestion.pipeline import REGISTERED_KEYS

_NON_TERMINAL = {IngestStatus.DOWNLOADING, IngestStatus.PARSING, IngestStatus.LOADING}

logger = __import__("logging").getLogger(__name__)

router = APIRouter()


# ── Trigger ──


@router.post(
    "/trigger", status_code=status.HTTP_202_ACCEPTED, operation_id="triggerPipeline"
)
async def trigger_pipeline(
    body: PipelineTriggerRequest,
    session: SessionDep,
    calendar: CalendarDep,
    arq: ArqPoolDep,
) -> PipelineTriggerResponse:
    if not await calendar.is_trading_day(session=session, trade_date=body.trade_date):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Not a trading day")

    existing = await session.scalar(
        select(DownloadAudit.status)
        .where(
            DownloadAudit.trade_date == body.trade_date,
            DownloadAudit.status.in_(_NON_TERMINAL),
        )
        .limit(1)
    )
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Pipeline already in progress for this date",
        )

    job_id = uuid.uuid4()
    session.add(PipelineJob(id=job_id, trade_date=body.trade_date))
    await session.flush()

    enqueued = await arq.enqueue_job(
        "run_pipeline_job",
        trade_date=body.trade_date.isoformat(),
        job_id=str(job_id),
        _job_id=str(job_id),
    )
    if enqueued is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="A job for this date is already queued",
        )

    status_url = f"{settings.API_V1_STR}/pipeline/status?trade_date={body.trade_date.isoformat()}"
    return PipelineTriggerResponse(
        job_id=job_id,
        trade_date=body.trade_date,
        status_url=status_url,
        message="Pipeline triggered",
    )


@router.post(
    "/trigger/range",
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="triggerPipelineRange",
)
async def trigger_pipeline_range(
    body: PipelineTriggerRangeRequest,
    session: SessionDep,
    arq: ArqPoolDep,
) -> PipelineTriggerRangeResponse:
    if body.from_date > body.to_date:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="from_date must be before or equal to to_date",
        )

    registered_keys = [k.value for k in REGISTERED_KEYS]
    success_counts = (
        select(DownloadAudit.trade_date, func.count().label("cnt"))
        .where(
            DownloadAudit.file_key.in_(registered_keys),
            DownloadAudit.status == IngestStatus.SUCCESS,
        )
        .group_by(DownloadAudit.trade_date)
        .subquery()
    )

    rows = await session.execute(
        select(TradingDay.trade_date)
        .outerjoin(
            success_counts,
            success_counts.c.trade_date == TradingDay.trade_date,
        )
        .where(
            TradingDay.is_trading_day == True,  # noqa: E712
            TradingDay.trade_date.between(body.from_date, body.to_date),
            func.coalesce(success_counts.c.cnt, 0) < len(REGISTERED_KEYS),
        )
        .order_by(TradingDay.trade_date)
    )
    dates = [row[0] for row in rows]

    if not dates:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="No unprocessed dates in the requested range",
        )

    job_ids: list[uuid.UUID] = []
    for d in dates:
        job_id = uuid.uuid4()
        session.add(PipelineJob(id=job_id, trade_date=d))
        job_ids.append(job_id)
    await session.flush()

    for d, jid in zip(dates, job_ids, strict=True):
        await arq.enqueue_job(
            "run_pipeline_job",
            trade_date=d.isoformat(),
            job_id=str(jid),
            _job_id=str(jid),
        )

    return PipelineTriggerRangeResponse(
        from_date=body.from_date,
        to_date=body.to_date,
        total_dates=len(dates),
        job_ids=job_ids,
        message=f"Pipeline triggered for {len(dates)} dates",
    )


# ── Status (ingestion_log) ──


@router.get("/status", operation_id="getPipelineStatus")
async def get_pipeline_status(
    session: SessionDep,
    pagination: PaginationDep,
    trade_date: Annotated[
        date | None, Query(description="Filter by trading date")
    ] = None,
    file_key: Annotated[
        str | None, Query(description="Filter by file key (e.g. cm_bhavcopy_udiff)")
    ] = None,
    status: Annotated[
        IngestStatus | None,
        Query(description="Filter by pipeline status (e.g. SUCCESS, FAILED)"),
    ] = None,
) -> PaginatedResponse[PipelineStatusRow]:
    offset, limit = pagination
    filters: list[Any] = []

    if trade_date:
        filters.append(DownloadAudit.trade_date == trade_date)
    if file_key:
        filters.append(DownloadAudit.file_key == file_key)
    if status:
        filters.append(DownloadAudit.status == status)

    total = (
        await session.scalar(
            select(func.count()).select_from(DownloadAudit).where(*filters)
        )
    ) or 0

    rows = (
        await session.scalars(
            select(DownloadAudit)
            .where(*filters)
            .order_by(DownloadAudit.trade_date.desc(), DownloadAudit.file_key.asc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    pages = (total + limit - 1) // limit if limit > 0 else 1
    page = offset // limit + 1

    return PaginatedResponse(
        items=[PipelineStatusRow.model_validate(r) for r in rows],
        total=total,
        page=page,
        size=limit,
        pages=pages,
    )


# ── Job CRUD ──


@router.get("/jobs", operation_id="listPipelineJobs")
async def list_pipeline_jobs(
    session: SessionDep,
    pagination: PaginationDep,
    status: Annotated[
        JobStatus | None,
        Query(description="Filter by job status"),
    ] = None,
) -> PaginatedResponse[PipelineJobRow]:
    offset, limit = pagination
    filters: list[Any] = []
    if status:
        filters.append(PipelineJob.status == status)

    total = (
        await session.scalar(
            select(func.count()).select_from(PipelineJob).where(*filters)
        )
    ) or 0

    rows = (
        await session.scalars(
            select(PipelineJob)
            .where(*filters)
            .order_by(PipelineJob.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    pages = (total + limit - 1) // limit if limit > 0 else 1
    page = offset // limit + 1

    return PaginatedResponse(
        items=[PipelineJobRow.model_validate(r) for r in rows],
        total=total,
        page=page,
        size=limit,
        pages=pages,
    )


@router.get("/jobs/{job_id}", operation_id="getPipelineJob")
async def get_pipeline_job(
    job_id: uuid.UUID,
    session: SessionDep,
) -> PipelineJobRow:
    job = await session.get(PipelineJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job not found")
    return PipelineJobRow.model_validate(job)


@router.post(
    "/jobs/{job_id}/cancel",
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="cancelPipelineJob",
)
async def cancel_pipeline_job(
    job_id: uuid.UUID,
    session: SessionDep,
    redis: RedisDep,
    arq: ArqPoolDep,
    pagination: PaginationDep,
) -> dict[str, str]:
    job = await session.get(PipelineJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job not found")
    if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"Job already in terminal state: {job.status.value}",
        )

    await arq.cancel_job(str(job_id))  # type: ignore[reportAttributeAccessIssue] # pyright: ignore[reportAttributeAccessIssue]
    return {"detail": "Cancel requested"}


@router.post(
    "/jobs/{job_id}/pause",
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="pausePipelineJob",
)
async def pause_pipeline_job(
    job_id: uuid.UUID,
    session: SessionDep,
    redis: RedisDep,
) -> dict[str, str]:
    job = await session.get(PipelineJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job not found")
    if job.status != JobStatus.RUNNING:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"Cannot pause job in state: {job.status.value}",
        )

    await redis.set(f"pipeline:pause:{job_id}", "1")
    return {"detail": "Pause requested"}


@router.post(
    "/jobs/{job_id}/resume",
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="resumePipelineJob",
)
async def resume_pipeline_job(
    job_id: uuid.UUID,
    session: SessionDep,
    redis: RedisDep,
) -> dict[str, str]:
    job = await session.get(PipelineJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job not found")
    if job.status != JobStatus.RUNNING:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"Cannot resume job in state: {job.status.value}",
        )

    await redis.delete(f"pipeline:pause:{job_id}")
    return {"detail": "Resume requested"}
