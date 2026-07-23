"""
Orchestrates download → parse → load for one or more trading dates.

Only processes FileKeys that have both a registered parser and loader.
Unregistered keys are silently skipped (no audit row created).

Currently supported (4 of ~20 FileKeys):
  CM_BHAVCOPY_UDIFF  → CmBhavcopyParser   + CmEodLoader
  FO_BHAVCOPY_UDIFF  → FoBhavcopyParser   + FoEodLoader
  FO_PARTICIPANT_OI  → ParticipantOiParser + ParticipantOiLoader
  INDEX_SNAPSHOT     → IndexSnapshotParser + IndexSnapshotLoader
"""

import asyncio
import logging
import shutil
import time
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Self, cast

import asyncpg
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.arq_config import JobContext
from app.core.config import settings
from app.core.enums import DownloadStatus, FileKey, IngestStatus
from app.db.models.download_audit import DownloadAudit
from app.ingestion.downloader.service import DownloadService
from app.ingestion.loaders.base import BaseLoader
from app.ingestion.parsers.base import BaseParser

logger = logging.getLogger(__name__)

REGISTERED_KEYS: frozenset[FileKey] = frozenset(
    {
        FileKey.CM_BHAVCOPY_UDIFF,
        FileKey.FO_BHAVCOPY_UDIFF,
        FileKey.FO_PARTICIPANT_OI,
        FileKey.INDEX_SNAPSHOT,
    }
)


@dataclass
class FilePipelineResult:
    """Outcome for a single file key on a given date."""

    file_key: FileKey
    status: IngestStatus
    rows_inserted: int = 0
    error: str | None = None


@dataclass
class PipelineResult:
    """Aggregate outcome for one trading date."""

    trade_date: date
    files: list[FilePipelineResult] = field(default_factory=list)

    @property
    def all_succeeded(self: Self) -> bool:
        return all(f.status == IngestStatus.SUCCESS for f in self.files)

    @property
    def any_failed(self: Self) -> bool:
        return any(f.status == IngestStatus.FAILED for f in self.files)


class IngestionPipeline:
    """Orchestrates download → parse → load for trading dates.

    Stateless — each ``run()`` call is independent and accepts the
    database session.  Does not manage task lifecycles or in-memory
    job registries.
    """

    def __init__(
        self: Self,
        *,
        download_service: DownloadService,
        parsers: dict[FileKey, BaseParser],
        loaders: dict[FileKey, BaseLoader],
    ) -> None:
        self._download_service = download_service
        self._parsers = parsers
        self._loaders = loaders

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(
        self: Self,
        trade_date: date,
        *,
        session: AsyncSession,
        ctx: JobContext | None = None,
    ) -> PipelineResult:
        """Run full pipeline for a single trading date.

        Iterates over all FileKeys returned by ``build_urls()``.
        Each supported key goes through::

            DOWNLOAD → audit(DOWNLOADING)
                    → audit(FAILED) on download failure
                    → PARSE   → audit(PARSING)
                    → LOAD    → audit(LOADING → SUCCESS via loader)

        Unregistered keys are silently skipped.

        Parameters
        ----------
        trade_date:
            Trading date to process.
        session:
            SQLAlchemy ``AsyncSession`` inside an open transaction.
            The caller controls commit / rollback.
        ctx:
            Optional ``JobContext`` for cooperative cancellation/pause
            and progress publishing.  When ``None`` (backfill), no
            checkpoints are evaluated.

        Returns
        -------
        PipelineResult
            Per-file-key status and aggregate helpers.
        """
        conn = await session.connection()
        raw = await conn.get_raw_connection()
        asyncpg_conn = cast(asyncpg.Connection, raw.driver_connection)

        try:
            summary = await self._download_service.download_eod(trade_date=trade_date)
        except Exception:
            logger.exception("Download failed for %s", trade_date)
            return PipelineResult(
                trade_date=trade_date,
                files=[
                    FilePipelineResult(
                        file_key=k,
                        status=IngestStatus.FAILED,
                    )
                    for k in REGISTERED_KEYS
                ],
            )

        logger.info(
            "Download complete for %s — %d succeeded, %d failed",
            trade_date,
            len(summary.succeeded),
            len(summary.failed),
        )

        file_results: list[FilePipelineResult] = []

        for dr in summary.results:
            if dr.key not in REGISTERED_KEYS:
                continue

            # Cooperative checkpoint before each file key
            if ctx:
                await ctx.wait_if_paused()

            try:
                await _upsert_audit(
                    session,
                    trade_date,
                    dr.key,
                    IngestStatus.DOWNLOADING,
                    file_name=dr.file_name,
                    url=dr.url,
                    file_size_bytes=dr.file_size_bytes,
                    download_seconds=dr.download_seconds,
                    job_id=ctx.job_id if ctx else None,
                )

                if dr.status not in (
                    DownloadStatus.SUCCESS,
                    DownloadStatus.ALREADY_EXISTS,
                ):
                    logger.warning(
                        "Download failed for %s — %s", dr.key, dr.status.value
                    )
                    await _upsert_audit(
                        session,
                        trade_date,
                        dr.key,
                        IngestStatus.FAILED,
                        error_message=dr.status.value,
                    )
                    file_results.append(
                        FilePipelineResult(
                            file_key=dr.key,
                            status=IngestStatus.FAILED,
                            error=dr.status.value,
                        )
                    )
                    continue

                file_path: Path | None = dr.extracted[0] if dr.extracted else dr.path
                if file_path is None:
                    raise RuntimeError(f"No file path for {dr.key}")

                parser = self._parsers[dr.key]

                await _upsert_audit(session, trade_date, dr.key, IngestStatus.PARSING)
                t0 = time.perf_counter()
                parse_result = await parser.parse(file_path, trade_date=trade_date)
                elapsed_parse = round(time.perf_counter() - t0, 4)
                parse_result = replace(parse_result, parse_seconds=elapsed_parse)
                logger.debug(
                    "Parsed %s — %d rows, %d rejected (%.2fs)",
                    dr.key,
                    parse_result.total_rows,
                    parse_result.rejected_rows,
                    elapsed_parse,
                )

                await _upsert_audit(session, trade_date, dr.key, IngestStatus.LOADING)
                loader = self._loaders[dr.key]
                t0 = time.perf_counter()
                rows = await loader.load(
                    conn=asyncpg_conn,
                    result=parse_result,
                    job_id=ctx.job_id if ctx else None,
                )
                elapsed_load = round(time.perf_counter() - t0, 4)
                # The loader's _upsert_audit stored load_seconds=None (not yet known).
                # Update the audit row with the real timing.
                await _upsert_audit(
                    session,
                    trade_date,
                    dr.key,
                    IngestStatus.SUCCESS,
                    load_seconds=elapsed_load,
                )
                logger.debug("Loaded %s — %d rows (%.2fs)", dr.key, rows, elapsed_load)

                file_results.append(
                    FilePipelineResult(
                        file_key=dr.key,
                        status=IngestStatus.SUCCESS,
                        rows_inserted=rows,
                    )
                )

                if ctx:
                    await ctx.publish_progress(
                        trade_date=trade_date.isoformat(),
                        file_key=dr.key.value,
                        status=IngestStatus.SUCCESS.value,
                        rows_inserted=rows,
                    )

            except asyncio.CancelledError:
                await _upsert_audit(
                    session,
                    trade_date,
                    dr.key,
                    IngestStatus.CANCELLED,
                    error_message="cancelled by user",
                )
                file_results.append(
                    FilePipelineResult(
                        file_key=dr.key,
                        status=IngestStatus.CANCELLED,
                        error="cancelled by user",
                    )
                )
                raise

            except Exception as exc:
                logger.exception("Pipeline failed for %s on %s", dr.key, trade_date)
                await _upsert_audit(
                    session,
                    trade_date,
                    dr.key,
                    IngestStatus.FAILED,
                    error_message=str(exc),
                )
                file_results.append(
                    FilePipelineResult(
                        file_key=dr.key, status=IngestStatus.FAILED, error=str(exc)
                    )
                )

        return PipelineResult(trade_date=trade_date, files=file_results)

    async def run_range(
        self: Self,
        dates: Sequence[date],
        *,
        session_factory: async_sessionmaker[AsyncSession],
        concurrency: int = 8,
    ) -> list[PipelineResult]:
        """Run pipeline for multiple dates with bounded concurrency.

        Collects all results — a failure on one date does not abort
        the remaining dates.  Failed dates can be retried individually.

        Parameters
        ----------
        dates:
            Trading dates to process.  The caller (backfill script / API
            route) is responsible for querying ``trading_days``.
        session_factory:
            ``async_sessionmaker`` — a new session is created for each
            concurrent ``run()`` call.
        concurrency:
            Maximum concurrent ``run()`` calls.

        Returns
        -------
        list[PipelineResult]
            One result per date, in input order.
        """
        sem = asyncio.Semaphore(concurrency)

        async def _run_one(d: date) -> PipelineResult:
            async with sem, session_factory() as session, session.begin():
                return await self.run(d, session=session)

        results = await asyncio.gather(
            *[_run_one(d) for d in dates], return_exceptions=True
        )

        processed: list[PipelineResult] = []
        for d, r in zip(dates, results, strict=False):
            if isinstance(r, BaseException):
                logger.error("Pipeline raised for %s: %s", d, r)
                processed.append(
                    PipelineResult(
                        trade_date=d,
                        files=[
                            FilePipelineResult(
                                file_key=FileKey.CM_BHAVCOPY_UDIFF,
                                status=IngestStatus.FAILED,
                                error=str(r),
                            )
                        ],
                    )
                )
            else:
                processed.append(r)

        return processed

    @staticmethod
    async def reset(
        trade_date: date,
        *,
        session: AsyncSession,
    ) -> None:
        """Delete audit rows and downloaded files for a trading date.

        Does **not** touch database records (``cm_eod``, ``fo_eod``,
        etc.) — only the ``ingestion_log`` audit trail and raw files
        under ``RAW_DATA_DIR``.
        """
        result = await session.execute(
            select(DownloadAudit).where(DownloadAudit.trade_date == trade_date)
        )
        for row in result.scalars():
            await session.delete(row)
        await session.flush()

        date_dir = settings.RAW_DATA_DIR / trade_date.strftime("%Y%m%d")
        if date_dir.exists():
            shutil.rmtree(date_dir)
            logger.info("Removed raw data directory %s", date_dir)


# ---------------------------------------------------------------------------
# Internal helpers  (module-level so run_pipeline_job can use them too)
# ---------------------------------------------------------------------------


async def _upsert_audit(
    session: AsyncSession,
    trade_date: date,
    file_key: FileKey,
    status: IngestStatus,
    error_message: str | None = None,
    file_name: str | None = None,
    url: str | None = None,
    file_size_bytes: int = 0,
    download_seconds: float | None = None,
    rows_downloaded: int | None = None,
    parse_seconds: float | None = None,
    load_seconds: float | None = None,
    job_id: str | None = None,
) -> None:
    """Create or update the ``ingestion_log`` row for a (date, key)."""
    import uuid

    result = await session.execute(
        select(DownloadAudit).where(
            DownloadAudit.trade_date == trade_date,
            DownloadAudit.file_key == file_key.value,
        )
    )
    existing = result.scalar_one_or_none()

    if existing is not None:
        existing.status = status
        if error_message is not None:
            existing.error_message = error_message
        if file_name is not None:
            existing.file_name = file_name
        if url is not None:
            existing.url = url
        if file_size_bytes:
            existing.file_size_bytes = file_size_bytes
        if download_seconds is not None:
            existing.download_seconds = Decimal(str(download_seconds))
        if rows_downloaded is not None:
            existing.rows_downloaded = rows_downloaded
        if parse_seconds is not None:
            existing.parse_seconds = Decimal(str(parse_seconds))
        if load_seconds is not None:
            existing.load_seconds = Decimal(str(load_seconds))
        if job_id is not None:
            existing.job_id = uuid.UUID(job_id)
    else:
        audit = DownloadAudit(
            trade_date=trade_date,
            file_key=file_key.value,
            status=status.value,
            error_message=error_message,
            file_name=file_name,
            url=url,
            file_size_bytes=file_size_bytes,
            download_seconds=Decimal(str(download_seconds))
            if download_seconds is not None
            else None,
            rows_downloaded=rows_downloaded or 0,
            parse_seconds=Decimal(str(parse_seconds))
            if parse_seconds is not None
            else None,
            load_seconds=Decimal(str(load_seconds))
            if load_seconds is not None
            else None,
            job_id=uuid.UUID(job_id) if job_id else None,
        )
        session.add(audit)

    await session.flush()
