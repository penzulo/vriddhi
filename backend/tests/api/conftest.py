from collections.abc import AsyncGenerator
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_arq_pool, get_calendar, get_db, get_redis
from app.api.routers.cm import router as cm_router
from app.api.routers.fo import router as fo_router
from app.api.routers.indices import router as indices_router
from app.api.routers.pipeline import router as pipeline_router
from app.core.config import settings
from app.core.enums import IngestStatus, OptionType, ParticipantType
from app.db.models.cm_eod import CmEod
from app.db.models.download_audit import DownloadAudit
from app.db.models.fo_eod import FoEod
from app.db.models.index_snapshot import IndexSnapshot
from app.db.models.participant_oi import ParticipantOi


@pytest_asyncio.fixture
async def test_app(session) -> AsyncGenerator[AsyncClient]:
    app = FastAPI()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_calendar] = lambda: AsyncMock()
    app.dependency_overrides[get_arq_pool] = lambda: AsyncMock()
    app.dependency_overrides[get_redis] = lambda: AsyncMock()

    prefix = settings.API_V1_STR
    app.include_router(cm_router, prefix=f"{prefix}/cm")
    app.include_router(fo_router, prefix=f"{prefix}/fo")
    app.include_router(indices_router, prefix=f"{prefix}/indices")
    app.include_router(pipeline_router, prefix=f"{prefix}/pipeline")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        client.app = app  # expose for dep overrides in tests
        yield client


# ---------------------------------------------------------------------------
# Seed data fixtures
# ---------------------------------------------------------------------------

_BASE_DATE = date(2026, 3, 6)


@pytest_asyncio.fixture
async def seed_cm_eod(session) -> list[CmEod]:
    rows = [
        CmEod(
            symbol="RELIANCE",
            trade_date=_BASE_DATE,
            open=Decimal("1230.50"),
            high=Decimal("1250.00"),
            low=Decimal("1225.00"),
            close=Decimal("1245.75"),
            prev_close=Decimal("1235.00"),
            last_price=Decimal("1244.00"),
            vwap=Decimal("1245.00"),
            volume=2_500_000,
            turnover=Decimal("3100000000.00"),
            trades=15_000,
            delivery_qty=500_000,
            delivery_pct=Decimal("20.00"),
        ),
        CmEod(
            symbol="TCS",
            trade_date=_BASE_DATE,
            open=Decimal("3450.00"),
            high=Decimal("3490.00"),
            low=Decimal("3420.00"),
            close=Decimal("3480.50"),
            prev_close=Decimal("3445.00"),
            last_price=Decimal("3478.00"),
            vwap=Decimal("3465.00"),
            volume=1_200_000,
            turnover=Decimal("4158000000.00"),
            trades=8_500,
            delivery_qty=300_000,
            delivery_pct=Decimal("25.00"),
        ),
        CmEod(
            symbol="RELIANCE",
            trade_date=date(2026, 3, 5),
            open=Decimal("1210.00"),
            high=Decimal("1240.00"),
            low=Decimal("1205.00"),
            close=Decimal("1235.00"),
            prev_close=Decimal("1200.00"),
            last_price=Decimal("1233.00"),
            vwap=Decimal("1225.00"),
            volume=2_100_000,
            turnover=Decimal("2572500000.00"),
            trades=12_000,
            delivery_qty=400_000,
            delivery_pct=Decimal("19.05"),
        ),
    ]
    session.add_all(rows)
    await session.flush()
    return rows


@pytest_asyncio.fixture
async def seed_fo_eod(session) -> list[FoEod]:
    rows = [
        FoEod(
            symbol="RELIANCE",
            trade_date=_BASE_DATE,
            expiry_date=date(2026, 4, 30),
            option_type=OptionType.CE,
            strike_price=Decimal("1250.00"),
            instrument_type="OPTSTK",
            open=Decimal("45.00"),
            high=Decimal("48.50"),
            low=Decimal("42.00"),
            close=Decimal("46.75"),
            settle_price=Decimal("46.50"),
            prev_close=Decimal("44.00"),
            volume=150_000,
            turnover=Decimal("6975000.00"),
            open_interest=25_000,
            oi_change=1_200,
            underlying_close=Decimal("1245.75"),
        ),
        FoEod(
            symbol="RELIANCE",
            trade_date=_BASE_DATE,
            expiry_date=date(2026, 4, 30),
            option_type=OptionType.PE,
            strike_price=Decimal("1250.00"),
            instrument_type="OPTSTK",
            open=Decimal("55.00"),
            high=Decimal("58.00"),
            low=Decimal("52.00"),
            close=Decimal("56.25"),
            settle_price=Decimal("56.00"),
            prev_close=Decimal("54.00"),
            volume=120_000,
            turnover=Decimal("6750000.00"),
            open_interest=20_000,
            oi_change=-800,
            underlying_close=Decimal("1245.75"),
        ),
    ]
    session.add_all(rows)
    await session.flush()
    return rows


@pytest_asyncio.fixture
async def seed_participant_oi(session) -> list[ParticipantOi]:
    rows = [
        ParticipantOi(
            trade_date=_BASE_DATE,
            participant=ParticipantType.FII,
            future_long=1_500_000,
            future_short=1_200_000,
            option_call_long=2_000_000,
            option_call_short=1_800_000,
            option_put_long=1_600_000,
            option_put_short=1_900_000,
            total_long=(1_500_000 + 2_000_000 + 1_600_000),
            total_short=(1_200_000 + 1_800_000 + 1_900_000),
        ),
        ParticipantOi(
            trade_date=_BASE_DATE,
            participant=ParticipantType.DII,
            future_long=800_000,
            future_short=1_000_000,
            option_call_long=1_200_000,
            option_call_short=900_000,
            option_put_long=700_000,
            option_put_short=1_100_000,
            total_long=(800_000 + 1_200_000 + 700_000),
            total_short=(1_000_000 + 900_000 + 1_100_000),
        ),
    ]
    session.add_all(rows)
    await session.flush()
    return rows


@pytest_asyncio.fixture
async def seed_index_snapshot(session) -> list[IndexSnapshot]:
    rows = [
        IndexSnapshot(
            trade_date=_BASE_DATE,
            index_name="NIFTY 50",
            open=Decimal("22300.00"),
            high=Decimal("22450.00"),
            low=Decimal("22275.00"),
            close=Decimal("22380.50"),
            prev_close=Decimal("22210.00"),
            change_pts=Decimal("170.50"),
            change_pct=Decimal("0.7677"),
            volume=350_000_000,
            turnover=Decimal("780000000000.00"),
            pe_ratio=Decimal("22.50"),
            pb_ratio=Decimal("4.10"),
            div_yield=Decimal("1.35"),
        ),
        IndexSnapshot(
            trade_date=_BASE_DATE,
            index_name="BANK NIFTY",
            open=Decimal("48200.00"),
            high=Decimal("48500.00"),
            low=Decimal("48000.00"),
            close=Decimal("48450.75"),
            prev_close=Decimal("48100.00"),
            change_pts=Decimal("350.75"),
            change_pct=Decimal("0.7292"),
            volume=150_000_000,
            turnover=Decimal("725000000000.00"),
            pe_ratio=Decimal("18.75"),
            pb_ratio=Decimal("3.50"),
            div_yield=Decimal("1.10"),
        ),
    ]
    session.add_all(rows)
    await session.flush()
    return rows


@pytest_asyncio.fixture
async def seed_ingestion_log(session) -> list[DownloadAudit]:
    rows = [
        DownloadAudit(
            trade_date=_BASE_DATE,
            file_key="cm_bhavcopy_udiff",
            file_name="BhavCopy_NSE_CM_0_0_0_20260306.csv",
            status=IngestStatus.SUCCESS,
            rows_downloaded=1850,
            rows_inserted=1800,
            rows_skipped=50,
            rows_rejected=0,
            error_message=None,
            created_at=datetime(2026, 3, 6, 15, 30, tzinfo=UTC),
        ),
        DownloadAudit(
            trade_date=_BASE_DATE,
            file_key="fo_bhavcopy_udiff",
            file_name="BhavCopy_NSE_FO_0_0_0_20260306.csv",
            status=IngestStatus.SUCCESS,
            rows_downloaded=4500,
            rows_inserted=4450,
            rows_skipped=50,
            rows_rejected=0,
            error_message=None,
            created_at=datetime(2026, 3, 6, 15, 35, tzinfo=UTC),
        ),
        DownloadAudit(
            trade_date=date(2026, 3, 5),
            file_key="cm_bhavcopy_udiff",
            file_name="BhavCopy_NSE_CM_0_0_0_20260305.csv",
            status=IngestStatus.FAILED,
            rows_downloaded=0,
            rows_inserted=0,
            rows_skipped=0,
            rows_rejected=0,
            error_message="HTTP 404: file not found",
            created_at=datetime(2026, 3, 5, 15, 30, tzinfo=UTC),
        ),
    ]
    session.add_all(rows)
    await session.flush()
    return rows
