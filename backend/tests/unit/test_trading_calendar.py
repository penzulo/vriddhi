from datetime import date

import asyncpg
import pytest

from app.core.config import settings
from app.core.enums import HolidaySource
from app.ingestion.seed_calendar import generate_trading_days, seed


# ---------------------------------------------------------------------------
# generate_trading_days — unit tests, no DB required
# ---------------------------------------------------------------------------


class TestGenerateTradingDays:
    def test_returns_exactly_8400_rows(self) -> None:
        rows = generate_trading_days()
        assert (
            len(rows) == 8400
        ), f"Expected 8400 rows, got {len(rows)}"

    def test_date_range_spans_2005_to_2027(self) -> None:
        rows = generate_trading_days()
        assert rows[0][0] == date(2005, 1, 1), (
            f"First date should be 2005-01-01, got {rows[0][0]}"
        )
        assert rows[-1][0] == date(2027, 12, 31), (
            f"Last date should be 2027-12-31, got {rows[-1][0]}"
        )

    def test_known_nse_holidays_are_non_trading(self) -> None:
        rows = generate_trading_days()
        trading_dates = {r[0] for r in rows if r[1]}

        # Republic Day — always a market holiday when it falls on a weekday
        for h in [date(2005, 1, 26), date(2026, 1, 26)]:
            assert h not in trading_dates, (
                f"{h} is Republic Day and should be non-trading, but it's marked as trading"
            )

        # Gandhi Jayanti — 2026-10-02 is a Friday (trading day normally)
        gandhi = date(2026, 10, 2)
        assert gandhi not in trading_dates, (
            f"{gandhi} is Gandhi Jayanti and should be non-trading"
        )

    def test_saturdays_and_sundays_are_non_trading(self) -> None:
        rows = generate_trading_days()
        trading_dates = {r[0] for r in rows if r[1]}

        sat = date(2026, 3, 7)
        sun = date(2026, 3, 8)

        assert sat not in trading_dates, (
            f"{sat} is a Saturday and should not be a trading day"
        )
        assert sun not in trading_dates, (
            f"{sun} is a Sunday and should not be a trading day"
        )

    def test_weekend_holiday_name(self) -> None:
        rows = generate_trading_days()
        by_date = {r[0]: r for r in rows}

        sat = date(2026, 3, 7)
        sun = date(2026, 3, 8)

        assert by_date[sat][2] == "Weekend", (
            f"Saturday {sat} should have holiday_name='Weekend', got {by_date[sat][2]!r}"
        )
        assert by_date[sun][2] == "Weekend", (
            f"Sunday {sun} should have holiday_name='Weekend', got {by_date[sun][2]!r}"
        )

    def test_weekday_holiday_marked_as_market_holiday(self) -> None:
        rows = generate_trading_days()
        by_date = {r[0]: r for r in rows}

        # Republic Day 2005-01-26 is a Wednesday
        holiday = by_date[date(2005, 1, 26)]
        assert holiday[2] == "Market Holiday", (
            "2005-01-26 is Republic Day on a Wednesday, expected "
            f"holiday_name='Market Holiday', got {holiday[2]!r}"
        )

    def test_regular_weekday_is_trading_day(self) -> None:
        rows = generate_trading_days()
        by_date = {r[0]: r for r in rows}

        # 2005-01-03 is the first trading Monday of 2005
        trading = by_date[date(2005, 1, 3)]
        assert trading[1] is True, (
            f"2005-01-03 should be a trading day, got is_trading_day={trading[1]}"
        )
        assert trading[2] is None, (
            f"2005-01-03 is a trading day — holiday_name should be None, got {trading[2]!r}"
        )

    def test_segment_closed_flags_match_is_trading_day(self) -> None:
        rows = generate_trading_days()
        for r in rows[:5]:
            assert r[3] == (not r[1]), (
                f"{r[0]}: cm_closed={r[3]} should be {not r[1]} "
                f"(inverse of is_trading_day={r[1]})"
            )
            assert r[4] == (not r[1]), (
                f"{r[0]}: fo_closed={r[4]} should be {not r[1]}"
            )
            assert r[5] == (not r[1]), (
                f"{r[0]}: cd_closed={r[5]} should be {not r[1]}"
            )

    def test_is_muhurat_always_false(self) -> None:
        rows = generate_trading_days()
        muhurat_rows = [r for r in rows if r[6] is True]
        assert muhurat_rows == [], (
            f"Expected no Muhurat trading days, got {len(muhurat_rows)}: "
            f"{[r[0] for r in muhurat_rows[:5]]}"
        )

    def test_source_is_pandas_market_cal_for_all_rows(self) -> None:
        rows = generate_trading_days()
        expected = HolidaySource.PANDAS_MARKET_CAL.value
        for r in rows[:5]:
            assert r[7] == expected, (
                f"{r[0]}: expected source={expected!r}, got {r[7]!r}"
            )

    def test_year_matches_trade_date_year(self) -> None:
        rows = generate_trading_days()
        for r in rows[:5]:
            assert r[8] == r[0].year, (
                f"{r[0]}: year column={r[8]} does not match trade_date.year={r[0].year}"
            )

    def test_no_duplicate_trade_dates(self) -> None:
        rows = generate_trading_days()
        dates = [r[0] for r in rows]
        assert len(dates) == len(set(dates)), (
            f"Found {len(dates) - len(set(dates))} duplicate trade dates"
        )


# ---------------------------------------------------------------------------
# seed() — integration test, requires running Postgres
# ---------------------------------------------------------------------------


class TestSeedIntegration:
    @pytest.mark.asyncio
    async def test_seed_writes_all_rows_to_trading_days(self) -> None:
        dsn = settings.TEST_DATABASE_URL_SYNC.unicode_string()
        await seed(dsn)

        conn = await asyncpg.connect(dsn)
        try:
            count = await conn.fetchval("SELECT COUNT(*) FROM trading_days")
            assert count == 8400, (
                f"Expected 8400 rows in trading_days after seed, got {count}"
            )

            # Spot-check a known trading day
            row = await conn.fetchrow(
                "SELECT * FROM trading_days WHERE trade_date = $1",
                date(2005, 1, 3),
            )
            assert row is not None, "2005-01-03 should exist in trading_days"
            assert row["is_trading_day"] is True, (
                "2005-01-03 should be a trading day"
            )
            assert row["holiday_name"] is None, (
                "2005-01-03 should have no holiday_name"
            )

            # Spot-check a known holiday
            row = await conn.fetchrow(
                "SELECT * FROM trading_days WHERE trade_date = $1",
                date(2026, 1, 26),
            )
            assert row is not None, "2026-01-26 should exist in trading_days"
            assert row["is_trading_day"] is False, (
                "2026-01-26 (Republic Day) should not be a trading day"
            )
            assert row["holiday_name"] == "Market Holiday", (
                f"2026-01-26 should have holiday_name='Market Holiday', "
                f"got {row['holiday_name']!r}"
            )
        finally:
            await conn.execute("TRUNCATE TABLE trading_days")
            await conn.close()
