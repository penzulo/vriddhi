import asyncio
import logging
import time
from datetime import date
from http import HTTPStatus
from pathlib import Path
from typing import Literal

from app.core.config import settings
from app.core.enums import DownloadStatus, FileKey
from app.core.exceptions import BadZipError, FetchError
from app.db.session import async_session
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository
from app.ingestion.downloader.extractor import EXTRACTED_SUBDIR, FileExtractor
from app.ingestion.downloader.fetcher import FileFetcher
from app.ingestion.downloader.models import DownloadResult, EodDownloadSummary
from app.ingestion.downloader.session import NSESession
from app.ingestion.downloader.url_builder import ETF_REFERER, NSEUrlBuilder
from app.ingestion.downloader.writer import FileWriter

logger = logging.getLogger(__name__)


class DownloadService:
    """
    Downloads all NSE EoD files for a trading date or date range.

    Receives all dependencies via constructor — no globals, no imports
    of FastAPI or CLI concerns. Usable from the backfill script, the
    FastAPI trigger route, or a test with a mock session.

    Usage::

        async with NSESession() as session:
            service = DownloadService(session=session, calendar=repo)
            summary = await service.download_eod(trade_date=date(2026, 3, 6))
    """

    def __init__(
        self,
        *,
        session: NSESession,
        calendar: TradingCalendarRepository,
    ) -> None:
        self._session = session
        self._calendar = calendar
        self._fetcher = FileFetcher(session=session)
        self._writer = FileWriter()
        self._extractor = FileExtractor()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def download_eod(self, *, trade_date: date) -> EodDownloadSummary:
        """
        Downloads all NSE EoD files for a single trading date.

        Does not validate whether ``trade_date`` is a trading day —
        the caller is responsible for that check. The backfill script
        uses ``calendar.get_missing_dates()`` to build its work list;
        the FastAPI trigger route checks ``calendar.is_trading_day()``
        before calling here.

        Files already present on disk are recorded as ``ALREADY_EXISTS``
        and not re-downloaded. This makes the method safe to call
        repeatedly for the same date.
        """
        urls = NSEUrlBuilder.build_urls(trade_date=trade_date)
        results = await asyncio.gather(
            *[
                self._download_one(key=key, url=url, trade_date=trade_date)
                for key, url in urls.items()
            ],
            return_exceptions=False,
        )
        summary = EodDownloadSummary(trade_date=trade_date, results=list(results))
        logger.info(
            "EoD download complete.",
            extra={
                "trade_date": str(trade_date),
                "succeeded": len(summary.succeeded),
                "failed": len(summary.failed),
            },
        )
        return summary

    async def download_range(
        self,
        *,
        start: date,
        end: date,
        segment: Literal["cm", "fo"] = "cm",
    ) -> list[EodDownloadSummary]:
        """
        Downloads EoD files for all missing trading days in ``[start, end]``.

        Fetches only dates absent from the segment's reference table (via
        ``calendar.get_missing_dates``) so the backfill is resumable —
        re-running after a crash picks up exactly where it stopped.

        Concurrency is bounded by ``settings.PIPELINE_CONCURRENCY`` to
        avoid overwhelming NSE's servers.
        """
        async with async_session() as session:
            missing = await self._calendar.get_missing_dates(
                session=session, start=start, end=end, segment=segment
            )

        if not missing:
            logger.info(
                "No missing trading days in range — nothing to download.",
                extra={"start": str(start), "end": str(end)},
            )
            return []

        logger.info(
            "Starting ranged download.",
            extra={"start": str(start), "end": str(end), "dates": len(missing)},
        )

        sem = asyncio.Semaphore(settings.PIPELINE_CONCURRENCY)

        async def _bounded(d: date) -> EodDownloadSummary:
            async with sem:
                return await self.download_eod(trade_date=d)

        summaries = list(await asyncio.gather(*[_bounded(d) for d in missing]))
        return summaries

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    async def _download_one(
        self,
        *,
        key: FileKey,
        url: str | None,
        trade_date: date,
    ) -> DownloadResult:
        """Handles a single (key, url) pair — sentinel checks, fetch, write, extract."""

        # -- Sentinel: intentional no-op
        if url == "SKIP":
            return DownloadResult(
                key=key, status=DownloadStatus.SKIPPED, trade_date=trade_date
            )

        # -- Sentinel: manual download required
        if url is None:
            return DownloadResult(
                key=key, status=DownloadStatus.MANUAL_REQUIRED, trade_date=trade_date
            )

        dest = self._resolve_dest(key=key, url=url, trade_date=trade_date)

        # -- Skip already-downloaded files
        if dest.exists():
            extracted = self._existing_extracted(dest=dest, key=key)
            return DownloadResult(
                key=key,
                status=DownloadStatus.ALREADY_EXISTS,
                trade_date=trade_date,
                path=dest,
                extracted=extracted,
                url=url,
                file_name=dest.name,
                file_size_bytes=dest.stat().st_size,
            )

        # -- Extra headers for ETF endpoint
        extra_headers: dict[str, str] | None = (
            {"Referer": ETF_REFERER} if key == FileKey.ETF_EOD else None
        )

        try:
            data = await self._fetcher.fetch(url=url, extra_headers=extra_headers)
        except FetchError as exc:
            match exc.status_code:
                case HTTPStatus.NOT_FOUND:
                    status = DownloadStatus.NOT_FOUND
                case HTTPStatus.FORBIDDEN:
                    status = DownloadStatus.FORBIDDEN
                case HTTPStatus.REQUEST_TIMEOUT | HTTPStatus.GATEWAY_TIMEOUT:
                    status = DownloadStatus.TIMEOUT
                case _:
                    status = DownloadStatus.FAILED

            logger.warning(
                "Fetch failed.",
                extra={"key": key, "url": url, "reason": exc.reason},
            )
            return DownloadResult(
                key=key,
                status=status,
                trade_date=trade_date,
                error=exc.reason,
                url=url,
            )

        t0 = time.perf_counter()
        await self._writer.write(dest=dest, data=data)

        # -- Extract ZIPs
        extracted: list[Path] = []
        if key in FileKey.zip_files():
            try:
                extracted = await self._extractor.extract(zip_path=dest)
            except BadZipError as exc:
                logger.error(
                    "ZIP extraction failed.",
                    extra={"key": key, "path": str(dest), "reason": exc.reason},
                )
                return DownloadResult(
                    key=key,
                    status=DownloadStatus.BAD_ZIP,
                    trade_date=trade_date,
                    path=dest,
                    error=exc.reason,
                    url=url,
                    file_name=dest.name,
                    file_size_bytes=len(data),
                )

        elapsed = time.perf_counter() - t0
        return DownloadResult(
            key=key,
            status=DownloadStatus.SUCCESS,
            trade_date=trade_date,
            path=dest,
            extracted=extracted,
            url=url,
            file_name=dest.name,
            file_size_bytes=len(data),
            download_seconds=elapsed,
        )

    def _resolve_dest(self, *, key: FileKey, url: str, trade_date: date) -> Path:
        """
        Computes the absolute destination path for a file.
        """
        filename = (
            NSEUrlBuilder.build_dated_filename(key=key, trade_date=trade_date)
            or url.split("/")[-1].split("?")[0]  # strip query params (ETF URL)
        )
        return settings.RAW_DATA_DIR / trade_date.strftime("%Y%m%d") / filename

    @staticmethod
    def _existing_extracted(*, dest: Path, key: FileKey) -> list[Path]:
        """
        Returns already-extracted file paths if present, for ZIP keys.
        """
        if key not in FileKey.zip_files():
            return []
        extract_dir = dest.parent / EXTRACTED_SUBDIR
        if not extract_dir.exists():
            return []
        return sorted(extract_dir.iterdir())
