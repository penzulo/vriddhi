from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import PaginationDep, SessionDep
from app.api.schemas.common import PaginatedResponse
from app.api.schemas.fo import FoEodRow, ParticipantOiRow
from app.core.enums import OptionType, ParticipantType
from app.db.models.fo_eod import FoEod
from app.db.models.participant_oi import ParticipantOi

router = APIRouter()


@router.get("/eod")
async def list_fo_eod(
    session: SessionDep,
    pagination: PaginationDep,
    symbol: Annotated[
        str | None, Query(description="Symbol filter (partial match)")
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
    is_in_ban: Annotated[
        bool | None, Query(description="MWPL ban status filter")
    ] = None,
) -> PaginatedResponse[FoEodRow]:
    offset, limit = pagination
    filters = [FoEod.trade_date == FoEod.trade_date]

    if symbol:
        filters.append(FoEod.symbol.ilike(f"%{symbol}%"))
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


@router.get("/participant-oi")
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
