from http import HTTPStatus
from unittest import mock

import httpx

from app.core.enums import DownloadStatus, FileKey
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository
from app.ingestion.downloader.service import DownloadService
from app.ingestion.downloader.session import NSESession
from app.ingestion.downloader.url_builder import NSEUrlBuilder
from tests.fixtures.http import make_response, make_transport

SEED_COUNT = 2
CSV_BYTES = b"DATE,SYMBOL,OPEN,HIGH,LOW,CLOSE\n20260306,RELIANCE,1400,1450,1390,1430\n"


class _FakeCalendar(TradingCalendarRepository):
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        pass

    async def get_missing_dates(self, *, start, end, segment="cm"):
        return []

    async def is_trading_day(self, *, trade_date):
        return True


class _CalendarWithDates(TradingCalendarRepository):
    def __init__(self, dates) -> None:  # pyright: ignore[reportMissingSuperCall]
        self._dates = dates

    async def get_missing_dates(self, *, start, end, segment="cm"):
        return self._dates


# ---------------------------------------------------------------------------
# TestDownloadEodSentinelKeys
# ---------------------------------------------------------------------------


class TestDownloadEodSentinelKeys:
    async def test_skip_key_produces_skipped_status(self, udiff_date):
        mock_urls = {FileKey.FO_COMBINED_OI: "SKIP"}
        transport = make_transport(
            [make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.key == FileKey.FO_COMBINED_OI
        assert r.status == DownloadStatus.SKIPPED
        assert r.path is None
        assert r.error is None

    async def test_none_url_produces_manual_required_status(self, udiff_date):
        mock_urls = {FileKey.FII_DII_NSE: None}
        transport = make_transport(
            [make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.key == FileKey.FII_DII_NSE
        assert r.status == DownloadStatus.MANUAL_REQUIRED
        assert r.path is None
        assert r.error is None


# ---------------------------------------------------------------------------
# TestDownloadEodSuccess
# ---------------------------------------------------------------------------


class TestDownloadEodSuccess:
    async def test_successful_download_writes_file_to_disk(self, udiff_date, tmp_path):
        url = "https://nsearchives.nseindia.com/content/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=CSV_BYTES),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.SUCCESS
        assert r.path is not None
        assert r.path.exists()
        assert r.path.read_bytes() == CSV_BYTES
        assert r.error is None

    async def test_success_returns_empty_extracted_for_non_zip(
        self, udiff_date, tmp_path
    ):
        url = "https://nsearchives.nseindia.com/content/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=CSV_BYTES),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                summary = await service.download_eod(trade_date=udiff_date)

        assert summary.results[0].extracted == []


# ---------------------------------------------------------------------------
# TestDownloadEodAlreadyExists
# ---------------------------------------------------------------------------


class TestDownloadEodAlreadyExists:
    async def test_existing_file_returns_already_exists(self, udiff_date, tmp_path):
        url = "https://nsearchives.nseindia.com/content/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}

        dest = tmp_path / "20260306" / "shortselling.csv"
        dest.parent.mkdir(parents=True)
        dest.write_bytes(CSV_BYTES)

        transport = make_transport(
            [make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.ALREADY_EXISTS
        assert r.path == dest
        assert r.error is None
        assert r.extracted == []


# ---------------------------------------------------------------------------
# TestDownloadEodFetchErrors
# ---------------------------------------------------------------------------


class TestDownloadEodFetchErrors:
    async def test_404_maps_to_not_found(self, udiff_date):
        mock_urls = {FileKey.CM_SHORT_SELLING: "https://nse.com/test/shortselling.csv"}
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.NOT_FOUND),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.NOT_FOUND
        assert r.error is not None

    async def test_403_maps_to_forbidden(self, udiff_date):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.FORBIDDEN),
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.FORBIDDEN),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.FORBIDDEN
        assert r.error is not None

    async def test_504_maps_to_timeout(self, udiff_date):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}

        retry_count = 4
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                *[
                    make_response(status_code=HTTPStatus.GATEWAY_TIMEOUT)
                    for _ in range(retry_count)
                ],
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.TIMEOUT
        assert r.error is not None

    async def test_500_maps_to_failed(self, udiff_date):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}

        retry_count = 4
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                *[
                    make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR)
                    for _ in range(retry_count)
                ],
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.FAILED
        assert r.error is not None

    async def test_403_triggers_cookie_refresh_and_retry_then_succeeds(
        self, udiff_date, tmp_path
    ):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.FORBIDDEN),
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=CSV_BYTES),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.SUCCESS
        assert r.path is not None
        assert r.path.read_bytes() == CSV_BYTES


# ---------------------------------------------------------------------------
# TestDownloadEodBadZip
# ---------------------------------------------------------------------------


class TestDownloadEodBadZip:
    async def test_non_zip_bytes_for_zip_key_returns_bad_zip(
        self, udiff_date, tmp_path
    ):
        url = "https://nse.com/test/bhavcopy.csv.zip"
        mock_urls = {FileKey.CM_BHAVCOPY_UDIFF: url}
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=b"not,a,zip,file\n"),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.BAD_ZIP
        assert r.path is not None
        assert r.path.exists()
        assert r.error is not None


# ---------------------------------------------------------------------------
# TestDownloadEodSummaryProperties
# ---------------------------------------------------------------------------


class TestDownloadEodSummaryProperties:
    async def test_all_critical_succeeded_true_when_no_failures(
        self, udiff_date, tmp_path
    ):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {
            FileKey.CM_SHORT_SELLING: url,
            FileKey.FO_COMBINED_OI: "SKIP",
        }
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=CSV_BYTES),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                summary = await service.download_eod(trade_date=udiff_date)

        assert summary.all_critical_succeeded
        assert len(summary.succeeded) == 1
        assert len(summary.failed) == 0

    async def test_all_critical_succeeded_false_when_failures_exist(self, udiff_date):
        mock_urls = {FileKey.CM_SHORT_SELLING: "https://nse.com/test/shortselling.csv"}
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.NOT_FOUND),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert not summary.all_critical_succeeded
        assert len(summary.succeeded) == 0
        assert len(summary.failed) == 1


# ---------------------------------------------------------------------------
# TestDownloadRange
# ---------------------------------------------------------------------------


class TestDownloadRange:
    async def test_returns_empty_list_when_no_missing_dates(self, udiff_date):
        transport = make_transport(
            [make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            summaries = await service.download_range(
                start=udiff_date, end=udiff_date, segment="cm"
            )

        assert summaries == []

    async def test_downloads_missing_dates(self, udiff_date, tmp_path):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        calendar = _CalendarWithDates(dates=[udiff_date])

        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=CSV_BYTES),
            ]
        )
        async with NSESession(transport=transport) as session:
            service = DownloadService(session=session, calendar=calendar)
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                ms.PIPELINE_CONCURRENCY = 8
                summaries = await service.download_range(
                    start=udiff_date, end=udiff_date, segment="cm"
                )

        assert len(summaries) == 1
        assert summaries[0].trade_date == udiff_date
        assert summaries[0].results[0].status == DownloadStatus.SUCCESS


# ---------------------------------------------------------------------------
# TestDownloadEodErrors
# ---------------------------------------------------------------------------


class TestDownloadEodErrors:
    async def test_transport_error_maps_to_failed(self, udiff_date):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}

        class _ConnFailHandler:
            def __init__(self):
                self._calls = 0

            def __call__(self, request: httpx.Request) -> httpx.Response:
                self._calls += 1
                if self._calls <= SEED_COUNT:
                    return make_response(status_code=HTTPStatus.OK)
                raise httpx.ConnectError("Connection refused.", request=request)

        async with NSESession(
            transport=httpx.MockTransport(_ConnFailHandler())
        ) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.FAILED
        assert r.error is not None
        assert "Transport error" in r.error
