"""Integration tests for IngestionPipeline — real DB, parsers, loaders, mocked downloader."""

from collections.abc import AsyncGenerator
from datetime import date
from pathlib import Path
from typing import cast

import asyncpg
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.enums import DownloadStatus, FileKey, IngestStatus
from app.db.models.download_audit import DownloadAudit
from app.ingestion.downloader.models import DownloadResult, EodDownloadSummary
from app.ingestion.loaders.cm_eod import CmEodLoader
from app.ingestion.loaders.fo_eod import FoEodLoader
from app.ingestion.loaders.index_snapshot import IndexSnapshotLoader
from app.ingestion.loaders.participant_oi import ParticipantOiLoader
from app.ingestion.parsers.cm_bhavcopy import CmBhavcopyParser
from app.ingestion.parsers.fo_bhavcopy import FoBhavcopyParser
from app.ingestion.parsers.index_snapshot import IndexSnapshotParser
from app.ingestion.parsers.participant_oi import ParticipantOiParser
from app.ingestion.pipeline import REGISTERED_KEYS, IngestionPipeline

# ---------------------------------------------------------------------------
# Fixture CSV data (reuses parser-test content, one per registered key)
# ---------------------------------------------------------------------------

CM_CSV = """\
TckrSymb,FinInstrmNm,FinInstrmTp,SctySrs,ISIN,TradDt,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,TtlNbOfTxsExctd,TtlTradgVol,TtlTrfVal,SttlmPric
RELIANCE,RELIANCE INDUSTRIES LTD,STK,EQ,INE002A01018,2026-03-06,1230.50,1250.00,1225.00,1245.75,1244.00,1235.00,15000,2500000,3100000000.00,1245.00
TCS,TCS LTD,STK,EQ,INE467B01029,2026-03-06,3500.00,3520.00,3480.00,3510.50,3510.00,3495.00,8000,500000,1755000000.00,3510.00
HDFCBANK,HDFC BANK LTD,STK,EQ,INE040A01034,2026-03-06,1600.00,1620.00,1595.00,1615.25,1615.00,1605.00,12000,1800000,2900000000.00,1615.00
"""

FO_CSV = """\
TckrSymb,FinInstrmTp,TradDt,XpryDt,OptnTp,StrkPric,OpnPric,HghPric,LwPric,ClsPric,PrvsClsgPric,UndrlygPric,SttlmPric,TtlTradgVol,TtlTrfVal,OpnIntrst,ChngInOpnIntrst
NIFTY,IDF,2026-03-06,2026-04-30,,0,22000.00,22100.00,21900.00,22050.00,21980.00,22000.00,22050.00,500000,11000000000.00,100000,5000
RELIANCE,STO,2026-03-06,2026-04-30,CE,2500.00,150.00,160.00,145.00,155.00,148.00,2200.00,155.00,100000,15500000.00,50000,-2000
"""

POI_CSV = """\
"Participant wise Open Interest in Equity Derivatives as on Mar 06, 2026"
Client Type,Future Index Long,Future Index Short,Future Stock Long,Future Stock Short,Option Index Call Long,Option Index Put Long,Option Index Call Short,Option Index Put Short,Option Stock Call Long,Option Stock Put Long,Option Stock Call Short,Option Stock Put Short,Total Long Contracts,Total Short Contracts
FII,40000,20000,60000,30000,10000,8000,5000,7000,10000,2000,10000,1000,120000,60000
DII,30000,15000,50000,25000,8000,6000,4000,5000,7000,1000,8000,500,100000,46500
Pro,20000,10000,30000,15000,3000,2000,2000,3000,3000,500,2000,1000,57000,31500
Client,10000,5000,30000,20000,20000,15000,10000,8000,5000,3000,5000,3000,80000,51000
TOTAL,100000,50000,170000,90000,41000,31000,21000,23000,25000,6500,25000,5500,357000,189000
"""

IDX_CSV = """\
Index Name,Open Index Value,High Index Value,Low Index Value,Closing Index Value,Points Change,Change(%),Volume,Turnover (Rs. Cr.),P/E,P/B,Div Yield
NIFTY 50,22000.00,22100.00,21900.00,22050.00,70.00,0.32,500000000,110000000000.00,22.50,3.80,1.20
BANKNIFTY,48000.00,48500.00,47800.00,48300.00,100.00,0.21,200000000,96000000000.00,18.50,2.90,0.80
"""

FIXTURES: dict[FileKey, str] = {
    FileKey.CM_BHAVCOPY_UDIFF: CM_CSV,
    FileKey.FO_BHAVCOPY_UDIFF: FO_CSV,
    FileKey.FO_PARTICIPANT_OI: POI_CSV,
    FileKey.INDEX_SNAPSHOT: IDX_CSV,
}


# ---------------------------------------------------------------------------
# Fake download service — writes fixture CSVs to a temp dir
# ---------------------------------------------------------------------------


class FakeDownloadService:
    """Returns canned ``EodDownloadSummary`` with fixture CSVs on disk.

    Each ``download_eod()`` call writes CSV files into
    ``tmp_path / YYYYMMDD / <key>.csv`` so parsers can read from them.
    """

    def __init__(self, tmp_path: Path) -> None:
        self._tmp_path = tmp_path
        self._global_fail_keys: set[FileKey] = set()
        self._date_fail_keys: dict[date, set[FileKey]] = {}

    def fail_key(self, key: FileKey, *, on_date: date | None = None) -> None:
        if on_date is not None:
            self._date_fail_keys.setdefault(on_date, set()).add(key)
        else:
            self._global_fail_keys.add(key)

    async def download_eod(self, *, trade_date: date) -> EodDownloadSummary:
        results: list[DownloadResult] = []
        date_str = trade_date.isoformat()
        date_dir = self._tmp_path / trade_date.strftime("%Y%m%d")
        date_dir.mkdir(parents=True, exist_ok=True)

        fail_keys: set[FileKey] = self._global_fail_keys | self._date_fail_keys.get(
            trade_date, set()
        )

        for key, csv in FIXTURES.items():
            path = date_dir / f"{key.value}.csv"
            path.write_text(csv.replace("2026-03-06", date_str))

            if key in fail_keys:
                results.append(
                    DownloadResult(
                        key=key,
                        status=DownloadStatus.FAILED,
                        trade_date=trade_date,
                        error="simulated download failure",
                    )
                )
            else:
                results.append(
                    DownloadResult(
                        key=key,
                        status=DownloadStatus.SUCCESS,
                        trade_date=trade_date,
                        path=path,
                    )
                )

        # Include one unregistered key to test skipping behavior
        results.append(
            DownloadResult(
                key=FileKey.CM_MARKET_ACTIVITY,
                status=DownloadStatus.NOT_FOUND,
                trade_date=trade_date,
            )
        )

        return EodDownloadSummary(trade_date=trade_date, results=results)


# ---------------------------------------------------------------------------
# Pytest fixtures
# ---------------------------------------------------------------------------

_engine = create_async_engine(
    settings.TEST_DATABASE_URL.unicode_string(),
    poolclass=NullPool,
    echo=False,
)


@pytest.fixture(autouse=True)
async def _clean_committed_data() -> AsyncGenerator[None]:
    """Remove committed pipeline test data after each test.

    Tests that use ``pipeline_sesh`` roll back, so this is a no-op.
    Tests that use ``session_factory`` (``run_range``) commit and need cleanup.
    """
    yield
    async with _engine.begin() as conn:
        for t in (
            "cm_eod",
            "fo_eod",
            "fo_participant_oi",
            "index_snapshot",
            "ingestion_log",
        ):
            await conn.execute(text(f"DELETE FROM {t}"))


@pytest.fixture
def fake_download(tmp_path: Path) -> FakeDownloadService:
    return FakeDownloadService(tmp_path)


@pytest.fixture
def pipeline(fake_download: FakeDownloadService) -> IngestionPipeline:
    return IngestionPipeline(
        download_service=fake_download,  # pyright: ignore[reportArgumentType]
        parsers={
            FileKey.CM_BHAVCOPY_UDIFF: CmBhavcopyParser(),
            FileKey.FO_BHAVCOPY_UDIFF: FoBhavcopyParser(),
            FileKey.FO_PARTICIPANT_OI: ParticipantOiParser(),
            FileKey.INDEX_SNAPSHOT: IndexSnapshotParser(),
        },
        loaders={
            FileKey.CM_BHAVCOPY_UDIFF: CmEodLoader(),
            FileKey.FO_BHAVCOPY_UDIFF: FoEodLoader(),
            FileKey.FO_PARTICIPANT_OI: ParticipantOiLoader(),
            FileKey.INDEX_SNAPSHOT: IndexSnapshotLoader(),
        },
    )


@pytest.fixture
async def pipeline_sesh() -> AsyncGenerator[tuple[AsyncSession, asyncpg.Connection]]:
    """``(AsyncSession, asyncpg.Connection)`` sharing one transaction.

    The transaction is always rolled back at teardown — no committed data leaks.
    """
    async with _engine.connect() as conn:
        await conn.begin()
        raw = await conn.get_raw_connection()
        asyncpg_conn = cast(asyncpg.Connection, raw.driver_connection)
        async with AsyncSession(bind=conn, expire_on_commit=False) as session:
            yield session, asyncpg_conn
        await conn.rollback()


@pytest.fixture
def session_factory() -> async_sessionmaker[AsyncSession]:
    """``async_sessionmaker`` for ``run_range`` tests.

    Each call creates an independent session that manages its own transaction.
    Data is committed — cleaned up by ``_clean_committed_data``.
    """
    return async_sessionmaker(
        bind=_engine,
        expire_on_commit=False,
        class_=AsyncSession,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPipelineRun:
    """``IngestionPipeline.run()`` — single date, controlled transaction."""

    async def test_all_keys_succeed(
        self, pipeline: IngestionPipeline, pipeline_sesh
    ) -> None:
        session, aconn = pipeline_sesh
        result = await pipeline.run(date(2026, 3, 6), session=session)

        assert len(result.files) == 4
        for fpr in result.files:
            assert fpr.status == IngestStatus.SUCCESS, (
                f"{fpr.file_key} failed: {fpr.error}"
            )
        assert result.all_succeeded is True

        target_rows: dict[FileKey, int] = {
            FileKey.CM_BHAVCOPY_UDIFF: 3,
            FileKey.FO_BHAVCOPY_UDIFF: 2,
            FileKey.FO_PARTICIPANT_OI: 4,
            FileKey.INDEX_SNAPSHOT: 2,
        }
        for key, expected in target_rows.items():
            table = {
                FileKey.CM_BHAVCOPY_UDIFF: "cm_eod",
                FileKey.FO_BHAVCOPY_UDIFF: "fo_eod",
                FileKey.FO_PARTICIPANT_OI: "fo_participant_oi",
                FileKey.INDEX_SNAPSHOT: "index_snapshot",
            }[key]
            count = await aconn.fetchval(f"SELECT count(*) FROM {table}")
            assert count == expected, f"{table}: expected {expected}, got {count}"

    async def test_audit_written_for_each_key(
        self, pipeline: IngestionPipeline, pipeline_sesh
    ) -> None:
        session, _ = pipeline_sesh
        await pipeline.run(date(2026, 3, 6), session=session)

        rows = (await session.execute(select(DownloadAudit))).scalars().all()
        assert len(rows) == 4
        for row in rows:
            assert row.status == IngestStatus.SUCCESS
            assert row.file_key in REGISTERED_KEYS

    async def test_run_idempotent(
        self, pipeline: IngestionPipeline, pipeline_sesh
    ) -> None:
        session, aconn = pipeline_sesh
        await pipeline.run(date(2026, 3, 6), session=session)
        await pipeline.run(date(2026, 3, 6), session=session)

        for table in ("cm_eod", "fo_eod", "fo_participant_oi", "index_snapshot"):
            count = await aconn.fetchval(f"SELECT count(*) FROM {table}")
            assert count > 0, f"{table} is empty after two runs"

        audit_count = await aconn.fetchval(
            "SELECT count(*) FROM ingestion_log WHERE trade_date = '2026-03-06'"
        )
        assert audit_count == 4

    async def test_download_failed_key_marked_failed(
        self,
        fake_download: FakeDownloadService,
        pipeline: IngestionPipeline,
        pipeline_sesh,
    ) -> None:
        fake_download.fail_key(FileKey.CM_BHAVCOPY_UDIFF)
        session, _ = pipeline_sesh

        result = await pipeline.run(date(2026, 3, 6), session=session)

        assert len(result.files) == 4
        statuses = {fpr.file_key: fpr.status for fpr in result.files}
        assert statuses[FileKey.CM_BHAVCOPY_UDIFF] == IngestStatus.FAILED
        for k in (
            FileKey.FO_BHAVCOPY_UDIFF,
            FileKey.FO_PARTICIPANT_OI,
            FileKey.INDEX_SNAPSHOT,
        ):
            assert statuses[k] == IngestStatus.SUCCESS
        assert result.all_succeeded is False

    async def test_unregistered_keys_omitted(
        self, pipeline: IngestionPipeline, pipeline_sesh
    ) -> None:
        session, _ = pipeline_sesh
        result = await pipeline.run(date(2026, 3, 6), session=session)

        file_keys = {fpr.file_key for fpr in result.files}
        assert FileKey.CM_MARKET_ACTIVITY not in file_keys
        assert file_keys == REGISTERED_KEYS


class TestPipelineRunRange:
    """``IngestionPipeline.run_range()`` — multiple dates, concurrent."""

    async def test_two_dates_both_succeed(
        self, pipeline: IngestionPipeline, session_factory
    ) -> None:
        d1, d2 = date(2026, 3, 6), date(2026, 3, 9)
        results = await pipeline.run_range(
            [d1, d2], session_factory=session_factory, concurrency=2
        )

        assert len(results) == 2
        for r in results:
            assert r.all_succeeded, f"Date {r.trade_date} did not fully succeed"
            assert len(r.files) == 4

    async def test_one_date_fails_other_succeeds(
        self,
        fake_download: FakeDownloadService,
        pipeline: IngestionPipeline,
        session_factory,
    ) -> None:
        d1, d2 = date(2026, 3, 6), date(2026, 3, 9)
        fake_download.fail_key(FileKey.CM_BHAVCOPY_UDIFF, on_date=d1)
        results = await pipeline.run_range(
            [d1, d2], session_factory=session_factory, concurrency=2
        )

        assert len(results) == 2
        assert results[0].all_succeeded is False
        assert results[1].all_succeeded is True

    async def test_session_factory_error_writes_failed(
        self, pipeline: IngestionPipeline
    ) -> None:
        """Broken session factory simulates a crash; run_range wraps it as FAILED."""

        class _BrokenAsyncSession(AsyncSession):
            async def begin(self):
                raise RuntimeError("connection lost")

        bad_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=_engine,
            class_=_BrokenAsyncSession,
            expire_on_commit=False,
        )
        results = await pipeline.run_range(
            [date(2026, 3, 6)],
            session_factory=bad_factory,
            concurrency=1,
        )

        assert len(results) == 1
        assert results[0].any_failed


class TestPipelineReset:
    """``IngestionPipeline.reset()`` — deletes audit rows + raw data dir."""

    async def test_reset_clears_audit(
        self, pipeline: IngestionPipeline, pipeline_sesh
    ) -> None:
        session, _ = pipeline_sesh
        td = date(2026, 3, 6)
        await pipeline.run(td, session=session)

        assert (await session.scalar(select(DownloadAudit).limit(1))) is not None

        await IngestionPipeline.reset(td, session=session)

        count = await session.scalar(
            select(DownloadAudit).where(DownloadAudit.trade_date == td)
        )
        assert count is None

    async def test_reset_does_not_affect_other_dates(
        self, pipeline: IngestionPipeline, pipeline_sesh
    ) -> None:
        session, _ = pipeline_sesh
        td1, td2 = date(2026, 3, 6), date(2026, 3, 9)
        await pipeline.run(td1, session=session)
        await pipeline.run(td2, session=session)
        await IngestionPipeline.reset(td1, session=session)

        remaining = (
            (
                await session.execute(
                    select(DownloadAudit).order_by(DownloadAudit.trade_date)
                )
            )
            .scalars()
            .all()
        )
        assert len(remaining) == 4  # all 4 keys for td2
        for r in remaining:
            assert r.trade_date == td2
