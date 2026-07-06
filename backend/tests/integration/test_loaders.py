from datetime import date
from decimal import Decimal

import pandas as pd

from app.core.enums import FileKey, IngestStatus, OptionType, ParticipantType
from app.ingestion.loaders.cm_eod import CmEodLoader
from app.ingestion.loaders.fo_eod import FoEodLoader
from app.ingestion.loaders.index_snapshot import IndexSnapshotLoader
from app.ingestion.loaders.participant_oi import ParticipantOiLoader
from app.ingestion.parsers.models import ParseResult


class TestCmEodLoader:
    """End-to-end: DataFrame → ``cm_eod`` table via ``CmEodLoader``."""

    async def test_load_inserts_rows(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "symbol": ["RELIANCE", "TCS"],
                "trade_date": date(2026, 3, 6),
                "open": [Decimal("1230.50"), Decimal("3500.00")],
                "high": [Decimal("1250.00"), Decimal("3520.00")],
                "low": [Decimal("1225.00"), Decimal("3480.00")],
                "close": [Decimal("1245.75"), Decimal("3510.50")],
                "prev_close": [Decimal("1235.00"), Decimal("3495.00")],
                "last_price": [Decimal("1244.00"), Decimal("3510.00")],
                "vwap": [Decimal("1245.00"), Decimal("3510.00")],
                "volume": [2_500_000, 500_000],
                "turnover": [Decimal("3100000000.00"), Decimal("1755000000.00")],
                "trades": [15000, 8000],
                "delivery_qty": [500_000, 100_000],
                "delivery_pct": [Decimal("20.00"), Decimal("20.00")],
                "week52_high": [Decimal("1500.00"), Decimal("3600.00")],
                "week52_low": [Decimal("1100.00"), Decimal("3200.00")],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=2,
            inserted_rows=2,
            skipped_rows=0,
            rejected_rows=0,
        )

        rows = await CmEodLoader().load(asyncpg_conn, result)
        assert rows == 2

        # Verify data landed
        db_rows = await asyncpg_conn.fetch(
            "SELECT symbol, open, close FROM cm_eod ORDER BY symbol"
        )
        assert len(db_rows) == 2
        assert db_rows[0]["symbol"] == "RELIANCE"
        assert db_rows[0]["close"] == Decimal("1245.75")
        assert db_rows[1]["symbol"] == "TCS"

    async def test_load_idempotent(self, asyncpg_conn) -> None:
        """Loading the same data twice produces one copy."""
        df = pd.DataFrame(
            {
                "symbol": ["RELIANCE"],
                "trade_date": date(2026, 3, 6),
                "open": [Decimal("100.00")],
                "high": [Decimal("110.00")],
                "low": [Decimal("90.00")],
                "close": [Decimal("105.00")],
                "prev_close": [Decimal("100.00")],
                "last_price": [Decimal("104.00")],
                "vwap": [Decimal("103.00")],
                "volume": [1000],
                "turnover": [Decimal("100000.00")],
                "trades": [500],
                "delivery_qty": [200],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=1,
            inserted_rows=1,
            skipped_rows=0,
            rejected_rows=0,
        )

        loader = CmEodLoader()
        first = await loader.load(asyncpg_conn, result)
        second = await loader.load(asyncpg_conn, result)

        assert first == 1
        assert second == 1  # replaced, not duplicated

        count = await asyncpg_conn.fetchval("SELECT count(*) FROM cm_eod")
        assert count == 1

    async def test_load_empty_dataframe(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "symbol": pd.Series([], dtype=str),
                "trade_date": pd.Series([], dtype=object),
                "open": pd.Series([], dtype=object),
                "high": pd.Series([], dtype=object),
                "low": pd.Series([], dtype=object),
                "close": pd.Series([], dtype=object),
                "prev_close": pd.Series([], dtype=object),
                "last_price": pd.Series([], dtype=object),
                "vwap": pd.Series([], dtype=object),
                "volume": pd.Series([], dtype=int),
                "turnover": pd.Series([], dtype=object),
                "trades": pd.Series([], dtype=int),
                "delivery_qty": pd.Series([], dtype=int),
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=0,
            inserted_rows=0,
            skipped_rows=0,
            rejected_rows=0,
        )

        rows = await CmEodLoader().load(asyncpg_conn, result)
        assert rows == 0

    async def test_load_writes_audit(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "symbol": ["RELIANCE"],
                "trade_date": date(2026, 3, 6),
                "open": [Decimal("100.00")],
                "high": [Decimal("110.00")],
                "low": [Decimal("90.00")],
                "close": [Decimal("105.00")],
                "prev_close": [Decimal("100.00")],
                "last_price": [Decimal("104.00")],
                "vwap": [Decimal("103.00")],
                "volume": [1000],
                "turnover": [Decimal("100000.00")],
                "trades": [500],
                "delivery_qty": [200],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=1,
            inserted_rows=1,
            skipped_rows=0,
            rejected_rows=0,
        )

        await CmEodLoader().load(asyncpg_conn, result, load_seconds=0.5)

        audit = await asyncpg_conn.fetchrow(
            "SELECT * FROM ingestion_log WHERE trade_date = $1 AND file_key = $2",
            date(2026, 3, 6),
            FileKey.CM_BHAVCOPY_UDIFF.value,
        )
        assert audit is not None
        assert audit["status"] == IngestStatus.SUCCESS.value
        assert audit["rows_inserted"] == 1
        assert audit["rows_skipped"] == 0
        assert audit["load_seconds"] == Decimal("0.50")


class TestFoEodLoader:
    async def test_load_futures_and_options(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "symbol": ["NIFTY", "RELIANCE"],
                "trade_date": date(2026, 3, 6),
                "expiry_date": date(2026, 4, 30),
                "option_type": [None, OptionType.CE],
                "strike_price": [Decimal("0"), Decimal("2500.00")],
                "instrument_type": ["FUTIDX", "OPTSTK"],
                "open": [Decimal("22000.00"), Decimal("150.00")],
                "high": [Decimal("22100.00"), Decimal("160.00")],
                "low": [Decimal("21900.00"), Decimal("145.00")],
                "close": [Decimal("22050.00"), Decimal("155.00")],
                "settle_price": [Decimal("22050.00"), Decimal("155.00")],
                "prev_close": [Decimal("21980.00"), Decimal("148.00")],
                "volume": [500000, 100000],
                "turnover": [Decimal("11000000000.00"), Decimal("15500000.00")],
                "open_interest": [100000, 50000],
                "oi_change": [5000, -2000],
                "underlying_close": [Decimal("22000.00"), Decimal("2200.00")],
                "span_margin": [Decimal("1000000.00"), Decimal("800000.00")],
                "exposure_margin": [Decimal("500000.00"), Decimal("400000.00")],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=2,
            inserted_rows=2,
            skipped_rows=0,
            rejected_rows=0,
        )

        rows = await FoEodLoader().load(asyncpg_conn, result)
        assert rows == 2

        db_rows = await asyncpg_conn.fetch(
            "SELECT symbol, option_type, strike_price FROM fo_eod ORDER BY symbol"
        )
        assert len(db_rows) == 2
        assert db_rows[0]["option_type"] is None  # future
        assert db_rows[1]["option_type"] == OptionType.CE.value  # option
        assert db_rows[1]["strike_price"] == Decimal("2500.00")

    async def test_load_file_key(self) -> None:
        assert FoEodLoader.file_key == FileKey.FO_BHAVCOPY_UDIFF


class TestParticipantOiLoader:
    async def test_load_all_participants(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "trade_date": date(2026, 3, 6),
                "participant": [
                    ParticipantType.FII,
                    ParticipantType.DII,
                    ParticipantType.PRO,
                    ParticipantType.CLIENT,
                ],
                "future_long": [100000, 80000, 50000, 40000],
                "future_short": [50000, 40000, 30000, 20000],
                "option_call_long": [20000, 15000, 8000, 10000],
                "option_call_short": [15000, 10000, 6000, 8000],
                "option_put_long": [10000, 12000, 5000, 7000],
                "option_put_short": [8000, 9000, 4000, 5000],
                "total_long": [130000, 107000, 63000, 57000],
                "total_short": [73000, 59000, 40000, 33000],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=4,
            inserted_rows=4,
            skipped_rows=0,
            rejected_rows=0,
        )

        rows = await ParticipantOiLoader().load(asyncpg_conn, result)
        assert rows == 4

        db_rows = await asyncpg_conn.fetch(
            "SELECT participant, future_long, total_long "
            "FROM fo_participant_oi ORDER BY participant"
        )
        assert len(db_rows) == 4
        assert db_rows[0]["participant"] == ParticipantType.CLIENT.value
        assert db_rows[0]["future_long"] == 40000

    async def test_load_idempotent(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "trade_date": date(2026, 3, 6),
                "participant": [ParticipantType.FII],
                "future_long": [100000],
                "future_short": [50000],
                "option_call_long": [20000],
                "option_call_short": [15000],
                "option_put_long": [10000],
                "option_put_short": [8000],
                "total_long": [130000],
                "total_short": [73000],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=1,
            inserted_rows=1,
            skipped_rows=0,
            rejected_rows=0,
        )

        loader = ParticipantOiLoader()
        await loader.load(asyncpg_conn, result)
        await loader.load(asyncpg_conn, result)

        count = await asyncpg_conn.fetchval("SELECT count(*) FROM fo_participant_oi")
        assert count == 1

    async def test_load_file_key(self) -> None:
        assert ParticipantOiLoader.file_key == FileKey.FO_PARTICIPANT_OI


class TestIndexSnapshotLoader:
    async def test_load_multiple_indices(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "trade_date": date(2026, 3, 6),
                "index_name": ["NIFTY 50", "BANKNIFTY"],
                "open": [Decimal("22000.00"), Decimal("48000.00")],
                "high": [Decimal("22100.00"), Decimal("48500.00")],
                "low": [Decimal("21900.00"), Decimal("47800.00")],
                "close": [Decimal("22050.00"), Decimal("48300.00")],
                "prev_close": [Decimal("21980.00"), Decimal("48200.00")],
                "change_pts": [Decimal("70.00"), Decimal("100.00")],
                "change_pct": [Decimal("0.32"), Decimal("0.21")],
                "volume": [500000000, 200000000],
                "turnover": [Decimal("110000000000.00"), Decimal("96000000000.00")],
                "pe_ratio": [Decimal("22.50"), Decimal("18.50")],
                "pb_ratio": [Decimal("3.80"), Decimal("2.90")],
                "div_yield": [Decimal("1.20"), Decimal("0.80")],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=2,
            inserted_rows=2,
            skipped_rows=0,
            rejected_rows=0,
        )

        rows = await IndexSnapshotLoader().load(asyncpg_conn, result)
        assert rows == 2

        db_rows = await asyncpg_conn.fetch(
            "SELECT index_name, close, pe_ratio FROM index_snapshot ORDER BY index_name"
        )
        assert len(db_rows) == 2
        assert db_rows[0]["close"] == Decimal("48300.00")
        assert db_rows[0]["pe_ratio"] == Decimal("18.50")
        assert db_rows[1]["index_name"] == "NIFTY 50"

    async def test_load_idempotent(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "trade_date": date(2026, 3, 6),
                "index_name": ["NIFTY 50"],
                "open": [Decimal("22000.00")],
                "high": [Decimal("22100.00")],
                "low": [Decimal("21900.00")],
                "close": [Decimal("22050.00")],
                "prev_close": [Decimal("21980.00")],
                "change_pts": [Decimal("70.00")],
                "change_pct": [Decimal("0.32")],
                "volume": [500000000],
                "turnover": [Decimal("110000000000.00")],
                "pe_ratio": [Decimal("22.50")],
                "pb_ratio": [Decimal("3.80")],
                "div_yield": [Decimal("1.20")],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=1,
            inserted_rows=1,
            skipped_rows=0,
            rejected_rows=0,
        )

        loader = IndexSnapshotLoader()
        await loader.load(asyncpg_conn, result)
        await loader.load(asyncpg_conn, result)

        count = await asyncpg_conn.fetchval("SELECT count(*) FROM index_snapshot")
        assert count == 1

    async def test_load_file_key(self) -> None:
        assert IndexSnapshotLoader.file_key == FileKey.INDEX_SNAPSHOT


class TestAuditUpsertNoPriorRow:
    """When no ``ingestion_log`` row exists, the loader should INSERT one."""

    async def test_upsert_creates_row_when_missing(self, asyncpg_conn) -> None:
        df = pd.DataFrame(
            {
                "symbol": ["TEST"],
                "trade_date": date(2026, 3, 6),
                "open": [Decimal("100.00")],
                "high": [Decimal("110.00")],
                "low": [Decimal("90.00")],
                "close": [Decimal("105.00")],
                "prev_close": [Decimal("100.00")],
                "last_price": [Decimal("104.00")],
                "vwap": [Decimal("103.00")],
                "volume": [1000],
                "turnover": [Decimal("100000.00")],
                "trades": [500],
                "delivery_qty": [200],
            }
        )
        result = ParseResult(
            trade_date=date(2026, 3, 6),
            df=df,
            total_rows=1,
            inserted_rows=1,
            skipped_rows=0,
            rejected_rows=0,
        )

        await CmEodLoader().load(asyncpg_conn, result)

        count = await asyncpg_conn.fetchval(
            "SELECT count(*) FROM ingestion_log "
            "WHERE trade_date = $1 AND file_key = $2",
            date(2026, 3, 6),
            FileKey.CM_BHAVCOPY_UDIFF.value,
        )
        assert count == 1

    async def test_upsert_updates_existing(self, asyncpg_conn) -> None:
        """Insert two different loads; audit should have one row (updated)."""
        df1 = pd.DataFrame(
            {
                "symbol": ["A"],
                "trade_date": date(2026, 3, 6),
                "open": [Decimal("100.00")],
                "high": [Decimal("110.00")],
                "low": [Decimal("90.00")],
                "close": [Decimal("105.00")],
                "prev_close": [Decimal("100.00")],
                "last_price": [Decimal("104.00")],
                "vwap": [Decimal("103.00")],
                "volume": [1000],
                "turnover": [Decimal("100000.00")],
                "trades": [500],
                "delivery_qty": [200],
            }
        )
        r1 = ParseResult(date(2026, 3, 6), df1, 1, 1, 0, 0)

        df2 = pd.DataFrame(
            {
                "symbol": ["B"],
                "trade_date": date(2026, 3, 6),
                "open": [Decimal("200.00")],
                "high": [Decimal("210.00")],
                "low": [Decimal("190.00")],
                "close": [Decimal("205.00")],
                "prev_close": [Decimal("200.00")],
                "last_price": [Decimal("204.00")],
                "vwap": [Decimal("203.00")],
                "volume": [2000],
                "turnover": [Decimal("200000.00")],
                "trades": [1000],
                "delivery_qty": [400],
            }
        )
        r2 = ParseResult(date(2026, 3, 6), df2, 1, 1, 0, 0)

        loader = CmEodLoader()
        await loader.load(asyncpg_conn, r1)
        await loader.load(asyncpg_conn, r2)

        rows = await asyncpg_conn.fetch(
            "SELECT * FROM ingestion_log WHERE trade_date = $1 AND file_key = $2",
            date(2026, 3, 6),
            FileKey.CM_BHAVCOPY_UDIFF.value,
        )
        assert len(rows) == 1  # single audit row
        assert rows[0]["rows_inserted"] == 1  # last load's value
