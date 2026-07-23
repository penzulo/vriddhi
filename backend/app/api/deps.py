from typing import Annotated

from arq import ArqRedis
from fastapi import Depends, Query, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository


def get_calendar(request: Request) -> TradingCalendarRepository:
    return request.app.state.calendar


def get_arq_pool(request: Request) -> ArqRedis:
    return request.app.state.arq_pool


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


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
CalendarDep = Annotated[TradingCalendarRepository, Depends(get_calendar)]
SessionDep = Annotated[AsyncSession, Depends(get_db)]
ArqPoolDep = Annotated[ArqRedis, Depends(get_arq_pool)]
RedisDep = Annotated[Redis, Depends(get_redis)]
