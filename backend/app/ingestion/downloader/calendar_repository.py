from datetime import date
from typing import Final, Literal

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.cm_eod import CmEod
from app.db.models.fo_eod import FoEod
from app.db.models.trading_day import TradingDay

_ModelT = type[CmEod] | type[FoEod]

_SEGMENT_META: Final[dict[str, tuple[str, _ModelT]]] = {
    "cm": ("cm_closed", CmEod),
    "fo": ("fo_closed", FoEod),
}


def _get_model(segment: str) -> _ModelT:
    try:
        return _SEGMENT_META[segment][1]
    except KeyError:
        raise ValueError(f"Unknown segment {segment!r}.") from None


class TradingCalendarRepository:
    """Read-only calendar queries. All methods are static — inject session per call."""

    @staticmethod
    async def get_trading_days(
        *,
        session: AsyncSession,
        start: date,
        end: date,
        segment: Literal["cm", "fo"] = "cm",
    ) -> list[date]:
        closed_col = _SEGMENT_META[segment][0]
        rows = await session.execute(
            select(TradingDay.trade_date)
            .where(
                TradingDay.is_trading_day,
                ~getattr(TradingDay, closed_col),
                TradingDay.trade_date.between(start, end),
            )
            .order_by(TradingDay.trade_date)
        )
        return [row[0] for row in rows]

    @staticmethod
    async def get_missing_dates(
        *,
        session: AsyncSession,
        start: date,
        end: date,
        segment: Literal["cm", "fo"] = "cm",
    ) -> list[date]:
        closed_col = _SEGMENT_META[segment][0]
        model = _get_model(segment)

        subq = (
            select(model.trade_date)
            .where(model.trade_date == TradingDay.trade_date)
            .correlate(TradingDay)
        )

        rows = await session.execute(
            select(TradingDay.trade_date)
            .where(
                TradingDay.is_trading_day,
                ~getattr(TradingDay, closed_col),
                TradingDay.trade_date.between(start, end),
                ~exists(subq),
            )
            .order_by(TradingDay.trade_date)
        )
        return [row[0] for row in rows]

    @staticmethod
    async def is_trading_day(
        *,
        session: AsyncSession,
        trade_date: date,
    ) -> bool:
        row = await session.get(TradingDay, trade_date)
        return row.is_trading_day if row else False
