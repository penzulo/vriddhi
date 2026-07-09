from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import distinct, func, select

from app.api.deps import PaginationDep, SessionDep
from app.api.schemas.cm import CmEodRow, CmSymbolsResponse
from app.api.schemas.common import PaginatedResponse
from app.db.models.cm_eod import CmEod

router = APIRouter()


@router.get("/eod/symbols", operation_id="listCmEodSymbols")
async def list_cm_eod_symbols(
    session: SessionDep,
) -> CmSymbolsResponse:
    """
    Return the sorted list of all distinct CM equity symbols in ``cm_eod``.

    Uses the ``ix_cm_eod_symbol`` index for a fast index-only scan.
    Cache aggressively on the client — the universe of listed equities
    changes infrequently.
    """
    symbols = (
        await session.scalars(
            select(distinct(CmEod.symbol)).order_by(CmEod.symbol.asc())
        )
    ).all()
    return CmSymbolsResponse(symbols=list(symbols))


@router.get("/eod", operation_id="listCmEod")
async def list_cm_eod(
    session: SessionDep,
    pagination: PaginationDep,
    symbol: Annotated[
        str | None,
        Query(description="Exact symbol filter — use values from /eod/symbols"),
    ] = None,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    min_delivery_pct: Annotated[float | None, Query(ge=0, le=100)] = None,
    min_volume: Annotated[int | None, Query(ge=0)] = None,
) -> PaginatedResponse[CmEodRow]:
    offset, limit = pagination
    filters = [CmEod.trade_date == CmEod.trade_date]

    if symbol:
        # Exact equality — uses ix_cm_eod_symbol B-tree index.
        # Previously used ilike("%symbol%") which forced a full sequential scan.
        filters.append(CmEod.symbol == symbol)
    if from_date:
        filters.append(CmEod.trade_date >= from_date)
    if to_date:
        filters.append(CmEod.trade_date <= to_date)
    if min_delivery_pct is not None:
        filters.append(CmEod.delivery_pct >= min_delivery_pct)
    if min_volume is not None:
        filters.append(CmEod.volume >= min_volume)

    total = (
        await session.scalar(select(func.count()).select_from(CmEod).where(*filters))
    ) or 0

    rows = (
        await session.scalars(
            select(CmEod)
            .where(*filters)
            .order_by(CmEod.trade_date.desc(), CmEod.symbol.asc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    pages = (total + limit - 1) // limit if limit > 0 else 1
    page = offset // limit + 1

    return PaginatedResponse(
        items=[CmEodRow.model_validate(r) for r in rows],
        total=total,
        page=page,
        size=limit,
        pages=pages,
    )


@router.get("/eod/{symbol}", operation_id="getCmEodSymbol")
async def get_cm_eod_symbol(
    symbol: str,
    session: SessionDep,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
) -> list[CmEodRow]:
    filters = [CmEod.symbol == symbol]
    if from_date:
        filters.append(CmEod.trade_date >= from_date)
    if to_date:
        filters.append(CmEod.trade_date <= to_date)

    rows = (
        await session.scalars(
            select(CmEod).where(*filters).order_by(CmEod.trade_date.asc())
        )
    ).all()

    return [CmEodRow.model_validate(r) for r in rows]
