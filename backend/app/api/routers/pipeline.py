import logging
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import CalendarDep, PaginationDep, PipelineDep, SessionDep
from app.api.schemas.common import PaginatedResponse
from app.api.schemas.pipeline import (
    PipelineStatusRow,
    PipelineTriggerRangeRequest,
    PipelineTriggerRangeResponse,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
)
from app.core.config import settings
from app.core.enums import IngestStatus
from app.db.models.download_audit import DownloadAudit
from app.db.models.trading_day import TradingDay
from app.db.session import async_session as async_session_factory
from app.ingestion.pipeline import REGISTERED_KEYS, run_pipeline_job

_NON_TERMINAL = {IngestStatus.DOWNLOADING, IngestStatus.PARSING, IngestStatus.LOADING}

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/trigger", status_code=status.HTTP_202_ACCEPTED, operation_id="triggerPipeline"
)
async def trigger_pipeline(
    body: PipelineTriggerRequest,
    background_tasks: BackgroundTasks,
    session: SessionDep,
    calendar: CalendarDep,
    pipeline: PipelineDep,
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

    background_tasks.add_task(
        run_pipeline_job, body.trade_date, pipeline, async_session_factory
    )

    status_url = f"{settings.API_V1_STR}/pipeline/status?trade_date={body.trade_date.isoformat()}"
    return PipelineTriggerResponse(
        trade_date=body.trade_date,
        status_url=status_url,
        message="Pipeline triggered",
    )


async def _run_pipeline_range_job(
    from_date: date,
    to_date: date,
    pipeline: PipelineDep,
    concurrency: int,
) -> None:
    """Background job: find unprocessed dates in range and run the pipeline."""
    registered_keys = [k.value for k in REGISTERED_KEYS]
    async with async_session_factory() as session:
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
                TradingDay.trade_date.between(from_date, to_date),
                func.coalesce(success_counts.c.cnt, 0) < len(REGISTERED_KEYS),
            )
            .order_by(TradingDay.trade_date)
        )
        dates = [row[0] for row in rows]

    if not dates:
        logger.info("No unprocessed dates in range %s to %s.", from_date, to_date)
        return

    async with async_session_factory() as session:
        try:
            _ = await pipeline.run_range(
                dates, session_factory=async_session_factory, concurrency=concurrency
            )
        except Exception:
            logger.exception("Pipeline range job failed")


@router.post(
    "/trigger/range",
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="triggerPipelineRange",
)
async def trigger_pipeline_range(
    body: PipelineTriggerRangeRequest,
    background_tasks: BackgroundTasks,
    pipeline: PipelineDep,
) -> PipelineTriggerRangeResponse:
    if body.from_date > body.to_date:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="from_date must be before or equal to to_date",
        )

    registered_keys = [k.value for k in REGISTERED_KEYS]
    async with async_session_factory() as session:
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

    background_tasks.add_task(
        _run_pipeline_range_job,
        body.from_date,
        body.to_date,
        pipeline,
        body.concurrency,
    )

    return PipelineTriggerRangeResponse(
        from_date=body.from_date,
        to_date=body.to_date,
        total_dates=len(dates),
        message=f"Pipeline triggered for {len(dates)} dates",
    )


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
