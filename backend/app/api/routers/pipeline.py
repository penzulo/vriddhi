from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import CalendarDep, PaginationDep, PipelineDep, SessionDep
from app.api.schemas.common import PaginatedResponse
from app.api.schemas.pipeline import (
    PipelineStatusRow,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
)
from app.core.config import settings
from app.core.enums import IngestStatus
from app.db.models.download_audit import DownloadAudit
from app.db.session import async_session as async_session_factory
from app.ingestion.pipeline import run_pipeline_job

_NON_TERMINAL = {IngestStatus.DOWNLOADING, IngestStatus.PARSING, IngestStatus.LOADING}

router = APIRouter()


@router.post("/trigger", status_code=status.HTTP_202_ACCEPTED)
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


@router.get("/status")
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
    filters = [DownloadAudit.trade_date == DownloadAudit.trade_date]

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
