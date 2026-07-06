"""
Backfill pipeline for historical NSE data.

Usage:
    uv run backfill --from 2005-01-01 --to today --concurrency 8
"""

import argparse
import json
import logging
import sys
from datetime import date

import asyncpg
import uvloop
from sqlalchemy import func, select

from app.core.config import settings
from app.core.enums import FileKey, IngestStatus
from app.db.models.download_audit import DownloadAudit
from app.db.models.trading_day import TradingDay
from app.db.session import async_session
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository
from app.ingestion.downloader.service import DownloadService
from app.ingestion.downloader.session import NSESession
from app.ingestion.loaders.cm_eod import CmEodLoader
from app.ingestion.loaders.fo_eod import FoEodLoader
from app.ingestion.loaders.index_snapshot import IndexSnapshotLoader
from app.ingestion.loaders.participant_oi import ParticipantOiLoader
from app.ingestion.parsers.cm_bhavcopy import CmBhavcopyParser
from app.ingestion.parsers.fo_bhavcopy import FoBhavcopyParser
from app.ingestion.parsers.index_snapshot import IndexSnapshotParser
from app.ingestion.parsers.participant_oi import ParticipantOiParser
from app.ingestion.pipeline import REGISTERED_KEYS, IngestionPipeline, PipelineResult

logger = logging.getLogger(__name__)


def _build_pipeline(download_service: DownloadService) -> IngestionPipeline:
    return IngestionPipeline(
        download_service=download_service,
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


def _report(results: list[PipelineResult], output_format: str) -> bool:
    """Returns True if all dates succeeded."""
    if output_format == "json":
        data = [
            {
                "trade_date": r.trade_date.isoformat(),
                "all_succeeded": r.all_succeeded,
                "files": [
                    {
                        "file_key": f.file_key.value,
                        "status": f.status.value,
                        "rows_inserted": f.rows_inserted,
                        "error": f.error,
                    }
                    for f in r.files
                ],
            }
            for r in results
        ]
        print(json.dumps(data, indent=2))
    else:
        succeeded = sum(1 for r in results if r.all_succeeded)
        for r in results:
            ok = "PASS" if r.all_succeeded else "FAIL"
            logger.info(
                "%s: %s — %d/%d keys succeeded",
                r.trade_date,
                ok,
                sum(1 for f in r.files if f.status == IngestStatus.SUCCESS),
                len(r.files),
            )
        logger.info("Done: %d/%d dates OK.", succeeded, len(results))

    return all(r.all_succeeded for r in results)


async def _get_unprocessed_dates(start: date, end: date) -> list[date]:
    registered_keys = [k.value for k in REGISTERED_KEYS]
    async with async_session() as session:
        success_counts = (
            select(DownloadAudit.trade_date, func.count().label("cnt"))
            .where(
                DownloadAudit.file_key.in_(registered_keys),
                DownloadAudit.status == IngestStatus.SUCCESS,
            )
            .group_by(DownloadAudit.trade_date)
            .subquery()
        )

        rows = await session.execute(
            select(TradingDay.trade_date)
            .outerjoin(
                success_counts,
                success_counts.c.trade_date == TradingDay.trade_date,
            )
            .where(
                TradingDay.is_trading_day == True,  # noqa: E712
                TradingDay.trade_date.between(start, end),
                func.coalesce(success_counts.c.cnt, 0) < len(REGISTERED_KEYS),
            )
            .order_by(TradingDay.trade_date)
        )
        return [row[0] for row in rows]


async def async_main(
    from_date: date,
    to_date: date,
    concurrency: int,
    dry_run: bool,
    output_format: str,
) -> None:
    dates = await _get_unprocessed_dates(from_date, to_date)

    if not dates:
        logger.info("No unprocessed dates in range %s to %s.", from_date, to_date)
        return

    logger.info(
        "Found %d unprocessed dates from %s to %s.",
        len(dates),
        dates[0],
        dates[-1],
    )

    if dry_run:
        for d in dates:
            print(d.isoformat())
        return

    dsn = settings.DATABASE_URL.unicode_string()
    async with NSESession() as nse_session:
        cal_conn = await asyncpg.connect(dsn=dsn)
        try:
            calendar = TradingCalendarRepository(conn=cal_conn)
            download_service = DownloadService(session=nse_session, calendar=calendar)
            pipeline = _build_pipeline(download_service)

            results = await pipeline.run_range(
                dates, session_factory=async_session, concurrency=concurrency
            )
        finally:
            await cal_conn.close()

    all_ok = _report(results, output_format)
    if not all_ok:
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill NSE EoD data for a date range."
    )
    parser.add_argument(
        "--from",
        dest="from_date",
        type=date.fromisoformat,
        default=date(2005, 1, 1),
        help="Start date (inclusive, YYYY-MM-DD, default: 2005-01-01)",
    )
    parser.add_argument(
        "--to",
        dest="to_date",
        type=date.fromisoformat,
        default=date.today(),
        help="End date (inclusive, YYYY-MM-DD, default: today)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=8,
        help="Max concurrent downloads/parses/loads (default: 8)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only print unprocessed dates, don't download",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        dest="output_format",
        help="Output format (default: text)",
    )

    args = parser.parse_args()
    uvloop.run(
        async_main(
            from_date=args.from_date,
            to_date=args.to_date,
            concurrency=args.concurrency,
            dry_run=args.dry_run,
            output_format=args.output_format,
        )
    )


if __name__ == "__main__":
    main()
