from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import PaginationDep, SessionDep
from app.api.schemas.common import PaginatedResponse
from app.api.schemas.indices import IndexSnapshotRow
from app.db.models.index_snapshot import IndexSnapshot

router = APIRouter()


@router.get("", operation_id="listIndices")
async def list_indices(
    session: SessionDep,
    pagination: PaginationDep,
    index_name: Annotated[str | None, Query(description="Filter by index name")] = None,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
) -> PaginatedResponse[IndexSnapshotRow]:
    offset, limit = pagination
    filters = [IndexSnapshot.trade_date == IndexSnapshot.trade_date]

    if index_name:
        filters.append(IndexSnapshot.index_name == index_name)
    if from_date:
        filters.append(IndexSnapshot.trade_date >= from_date)
    if to_date:
        filters.append(IndexSnapshot.trade_date <= to_date)

    total = (
        await session.scalar(
            select(func.count()).select_from(IndexSnapshot).where(*filters)
        )
    ) or 0

    rows = (
        await session.scalars(
            select(IndexSnapshot)
            .where(*filters)
            .order_by(IndexSnapshot.trade_date.desc(), IndexSnapshot.index_name.asc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    pages = (total + limit - 1) // limit if limit > 0 else 1
    page = offset // limit + 1

    return PaginatedResponse(
        items=[IndexSnapshotRow.model_validate(r) for r in rows],
        total=total,
        page=page,
        size=limit,
        pages=pages,
    )
