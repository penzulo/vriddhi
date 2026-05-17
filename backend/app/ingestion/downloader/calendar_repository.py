from datetime import date
from typing import Final, Literal, Self

import asyncpg

_SEGMENT_META: Final[dict[str, tuple[str, str]]] = {
    "cm": ("cm_closed", "cm_eod"),
    "fo": ("fo_closed", "fo_eod"),
    "cd": ("cd_closed", "cd_eod"),
}


class TradingCalendarRepository:
    """
    Read-only queries against the ``trading_days`` table.
    Injected into ``DownloadService`` — never instantiated inside the service itself.
    """

    def __init__(self: Self, *, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def get_trading_days(
        self: Self,
        *,
        start: date,
        end: date,
        segment: Literal["cm", "fo", "cd"] = "cm",
    ) -> list[date]:
        """
        Returns all trading days in ``[start, end]`` inclusive for ``segment``.
        """
        closed_col, _ = _SEGMENT_META[segment]
        rows = await self._conn.fetch(
            f"""
            SELECT trade_date
            FROM   trading_days
            WHERE  is_trading_day = true
            AND    {closed_col} = false
            AND    trade_date BETWEEN $1 AND $2
            ORDER  BY trade_date
            """,
            start,
            end,
        )
        return [row["trade_date"] for row in rows]

    async def get_missing_dates(
        self: Self,
        *,
        start: date,
        end: date,
        segment: Literal["cm", "fo", "cd"] = "cm",
    ) -> list[date]:
        """
        Returns trading days in ``[start, end]`` that have no rows in the
        segment's reference table. Resumable — re-running after a crash
        picks up exactly where it stopped.
        """
        closed_col, ref_table = _SEGMENT_META[segment]
        rows = await self._conn.fetch(
            f"""
            SELECT td.trade_date
            FROM   trading_days td
            LEFT   JOIN {ref_table} ref
                   ON ref.trade_date = td.trade_date
            WHERE  td.is_trading_day = true
            AND    td.{closed_col} = false
            AND    td.trade_date BETWEEN $1 AND $2
            AND    ref.trade_date IS NULL
            ORDER  BY td.trade_date
            """,
            start,
            end,
        )
        return [row["trade_date"] for row in rows]

    async def is_trading_day(self: Self, *, trade_date: date) -> bool:
        """
        Returns `True` if `trade_date` is a trading day.
        Used by the daily scheduler before attempting a download.
        """
        row = await self._conn.fetchrow(
            """
            SELECT is_trading_day
            FROM trading_days
            WHERE trade_date = $1;
            """,
            trade_date,
        )
        if row is None:
            return False
        return bool(row["is_trading_day"])
