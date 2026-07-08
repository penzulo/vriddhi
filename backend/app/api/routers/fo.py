from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import distinct, func, select

from app.api.deps import PaginationDep, SessionDep
from app.api.schemas.common import PaginatedResponse
from app.api.schemas.fo import FoEodRow, FoSymbolsResponse, ParticipantOiRow
from app.core.enums import OptionType, ParticipantType
from app.db.models.fo_eod import FoEod
from app.db.models.participant_oi import ParticipantOi

router = APIRouter()


@router.get("/eod/symbols", operation_id="listFoEodSymbols")
async def list_fo_eod_symbols(
    session: SessionDep,
) -> FoSymbolsResponse:
    """
    Return the sorted list of all distinct F&O symbols present in ``fo_eod``.

    This is a tiny query (index-only scan on the leading ``symbol`` column of
    ``ix_fo_eod_symbol_date_expiry``).  The response should be cached
    aggressively on the client — it only changes when NSE adds/removes a
    symbol from the F&O segment, which happens at most once per month.
    """
    symbols = (
        await session.scalars(
            select(distinct(FoEod.symbol)).order_by(FoEod.symbol.asc())
        )
    ).all()
    return FoSymbolsResponse(symbols=list(symbols))


@router.get("/eod/{symbol}", operation_id="getFoEodSymbol")
async def get_fo_eod_symbol(
    session: SessionDep,
    symbol: str,
    instrument_type: Annotated[
        str | None,
        Query(description="Instrument type filter (FUTIDX / FUTSTK / OPTIDX / OPTSTK)"),
    ] = None,
    expiry_date: Annotated[
        date | None, Query(description="Filter by expiry date")
    ] = None,
) -> list[FoEodRow]:
    """
    Return all F&O EoD rows for a given symbol, ordered by trade date ascending.

    Supports optional filtering by ``instrument_type`` and ``expiry_date`` for
    narrowing to a specific contract series.
    """
    filters = [FoEod.symbol == symbol]
    if instrument_type:
        filters.append(FoEod.instrument_type == instrument_type)
    if expiry_date:
        filters.append(FoEod.expiry_date == expiry_date)

    rows = (
        await session.scalars(
            select(FoEod).where(*filters).order_by(FoEod.trade_date.asc())
        )
    ).all()

    return [FoEodRow.model_validate(r) for r in rows]


@router.get("/eod", operation_id="listFoEod")
async def list_fo_eod(
    session: SessionDep,
    pagination: PaginationDep,
    symbol: Annotated[
        str | None,
        Query(description="Exact symbol filter — use values from /eod/symbols"),
    ] = None,
    expiry_date: Annotated[
        date | None, Query(description="Filter by expiry date")
    ] = None,
    option_type: Annotated[
        OptionType | None, Query(description="Option type filter (CE / PE)")
    ] = None,
    strike_min: Annotated[
        float | None, Query(ge=0, description="Minimum strike price filter")
    ] = None,
    strike_max: Annotated[
        float | None, Query(ge=0, description="Maximum strike price filter")
    ] = None,
    instrument_type: Annotated[
        str | None,
        Query(description="Instrument type filter (FUTIDX / FUTSTK / OPTIDX / OPTSTK)"),
    ] = None,
    is_in_ban: Annotated[
        bool | None, Query(description="MWPL ban status filter")
    ] = None,
) -> PaginatedResponse[FoEodRow]:
    offset, limit = pagination
    filters = []

    if symbol:
        # Exact equality — uses the leading column of ix_fo_eod_symbol_date_expiry.
        # Previously used ilike("%symbol%") which forced a full sequential scan.
        filters.append(FoEod.symbol == symbol)
    if instrument_type:
        filters.append(FoEod.instrument_type == instrument_type)
    if expiry_date:
        filters.append(FoEod.expiry_date == expiry_date)
    if option_type:
        filters.append(FoEod.option_type == option_type)
    if strike_min is not None:
        filters.append(FoEod.strike_price >= strike_min)
    if strike_max is not None:
        filters.append(FoEod.strike_price <= strike_max)
    if is_in_ban is not None:
        filters.append(FoEod.is_in_ban == is_in_ban)

    total = (
        await session.scalar(select(func.count()).select_from(FoEod).where(*filters))
    ) or 0

    rows = (
        await session.scalars(
            select(FoEod)
            .where(*filters)
            .order_by(FoEod.trade_date.desc(), FoEod.symbol.asc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    pages = (total + limit - 1) // limit if limit > 0 else 1
    page = offset // limit + 1

    return PaginatedResponse(
        items=[FoEodRow.model_validate(r) for r in rows],
        total=total,
        page=page,
        size=limit,
        pages=pages,
    )


@router.get("/participant-oi", operation_id="listParticipantOi")
async def list_participant_oi(
    session: SessionDep,
    pagination: PaginationDep,
    trade_date: Annotated[
        date | None, Query(description="Filter by trading date")
    ] = None,
    participant: Annotated[
        ParticipantType | None,
        Query(description="Participant category filter (CLIENT / PRO / FII / DII)"),
    ] = None,
) -> PaginatedResponse[ParticipantOiRow]:
    offset, limit = pagination
    filters = [ParticipantOi.trade_date == ParticipantOi.trade_date]

    if trade_date:
        filters.append(ParticipantOi.trade_date == trade_date)
    if participant:
        filters.append(ParticipantOi.participant == participant)

    total = (
        await session.scalar(
            select(func.count()).select_from(ParticipantOi).where(*filters)
        )
    ) or 0

    rows = (
        await session.scalars(
            select(ParticipantOi)
            .where(*filters)
            .order_by(ParticipantOi.trade_date.desc(), ParticipantOi.participant.asc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    pages = (total + limit - 1) // limit if limit > 0 else 1
    page = offset // limit + 1

    return PaginatedResponse(
        items=[ParticipantOiRow.model_validate(r) for r in rows],
        total=total,
        page=page,
        size=limit,
        pages=pages,
    )
