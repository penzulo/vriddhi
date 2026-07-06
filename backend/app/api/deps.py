from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository
from app.ingestion.pipeline import IngestionPipeline


def get_pipeline(request: Request) -> IngestionPipeline:
    return request.app.state.pipeline


def get_calendar(request: Request) -> TradingCalendarRepository:
    return request.app.state.calendar


async def pagination(
    page: int = Query(1, ge=1),
    size: int = Query(
        settings.PAGINATION_DEFAULT_PAGE_SIZE,
        ge=1,
        le=settings.PAGINATION_MAX_PAGE_SIZE,
    ),
) -> tuple[int, int]:
    return (page - 1) * size, size


PaginationDep = Annotated[tuple[int, int], Depends(pagination)]
PipelineDep = Annotated[IngestionPipeline, Depends(get_pipeline)]
CalendarDep = Annotated[TradingCalendarRepository, Depends(get_calendar)]
SessionDep = Annotated[AsyncSession, Depends(get_db)]
