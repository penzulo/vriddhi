from http import HTTPStatus
from unittest import mock

from app.core.enums import DownloadStatus, FileKey
from app.ingestion.downloader.calendar_repository import TradingCalendarRepository
from app.ingestion.downloader.service import DownloadService
from app.ingestion.downloader.session import NSESession
from app.ingestion.downloader.url_builder import NSEUrlBuilder
from tests.fixtures.http import make_mock_session, make_response

CSV_BYTES = b"DATE,SYMBOL,OPEN,HIGH,LOW,CLOSE\n20260306,RELIANCE,1400,1450,1390,1430\n"


class _FakeCalendar(TradingCalendarRepository):
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        pass

    async def get_missing_dates(self, *, session, start, end, segment="cm"):
        return []

    async def is_trading_day(self, *, trade_date):
        return True


class _CalendarWithDates(TradingCalendarRepository):
    def __init__(self, dates) -> None:  # pyright: ignore[reportMissingSuperCall]
        self._dates = dates

    async def get_missing_dates(self, *, session, start, end, segment="cm"):
        return self._dates


class TestDownloadEodSentinelKeys:
    async def test_skip_key_produces_skipped_status(self, udiff_date):
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(
                NSEUrlBuilder,
                "build_urls",
                return_value={FileKey.FO_COMBINED_OI: "SKIP"},
            ):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.key == FileKey.FO_COMBINED_OI
        assert r.status == DownloadStatus.SKIPPED
        assert r.path is None
        assert r.error is None

    async def test_none_url_produces_manual_required_status(self, udiff_date):
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(
                NSEUrlBuilder, "build_urls", return_value={FileKey.FII_DII_NSE: None}
            ):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.key == FileKey.FII_DII_NSE
        assert r.status == DownloadStatus.MANUAL_REQUIRED
        assert r.path is None
        assert r.error is None


class TestDownloadEodSuccess:
    async def test_successful_download_writes_file_to_disk(self, udiff_date, tmp_path):
        url = "https://nsearchives.nseindia.com/content/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=200, content=CSV_BYTES)
            )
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
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=200, content=CSV_BYTES)
            )
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with (
                mock.patch("app.ingestion.downloader.service.settings") as ms,
                mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls),
            ):
                ms.RAW_DATA_DIR = tmp_path
                summary = await service.download_eod(trade_date=udiff_date)

        assert summary.results[0].extracted == []


class TestDownloadEodAlreadyExists:
    async def test_existing_file_returns_already_exists(self, udiff_date, tmp_path):
        url = "https://nsearchives.nseindia.com/content/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}

        dest = tmp_path / "20260306" / "shortselling.csv"
        dest.parent.mkdir(parents=True)
        dest.write_bytes(CSV_BYTES)

        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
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


class TestDownloadEodFetchErrors:
    async def test_404_maps_to_not_found(self, udiff_date):
        mock_urls = {FileKey.CM_SHORT_SELLING: "https://nse.com/test/shortselling.csv"}
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=404)
            )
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
        # _acquire_cookies makes 3 seed requests after refresh, so add 3 OK responses
        seed_ok = make_response(status_code=200, content=b"seed ok")
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                side_effect=[
                    make_response(status_code=HTTPStatus.FORBIDDEN),
                    seed_ok,
                    seed_ok,
                    seed_ok,
                    make_response(status_code=HTTPStatus.FORBIDDEN),
                ]
            )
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
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=HTTPStatus.GATEWAY_TIMEOUT)
            )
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
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR)
            )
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
        seed_ok = make_response(status_code=200, content=b"seed ok")
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                side_effect=[
                    make_response(status_code=HTTPStatus.FORBIDDEN),
                    seed_ok,
                    seed_ok,
                    seed_ok,
                    make_response(status_code=200, content=CSV_BYTES),
                ]
            )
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


class TestDownloadEodBadZip:
    async def test_non_zip_bytes_for_zip_key_returns_bad_zip(
        self, udiff_date, tmp_path
    ):
        url = "https://nse.com/test/bhavcopy.csv.zip"
        mock_urls = {FileKey.CM_BHAVCOPY_UDIFF: url}
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=200, content=b"not,a,zip,file\n")
            )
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


class TestDownloadEodSummaryProperties:
    async def test_all_critical_succeeded_true_when_no_failures(
        self, udiff_date, tmp_path
    ):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {
            FileKey.CM_SHORT_SELLING: url,
            FileKey.FO_COMBINED_OI: "SKIP",
        }
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=200, content=CSV_BYTES)
            )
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
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=404)
            )
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert not summary.all_critical_succeeded
        assert len(summary.succeeded) == 0
        assert len(summary.failed) == 1


class TestDownloadRange:
    async def test_returns_empty_list_when_no_missing_dates(self, udiff_date):
        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            summaries = await service.download_range(
                start=udiff_date, end=udiff_date, segment="cm"
            )

        assert summaries == []

    async def test_downloads_missing_dates(self, udiff_date, tmp_path):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        calendar = _CalendarWithDates(dates=[udiff_date])

        mock_session = make_mock_session()
        async with NSESession(client=mock_session) as session:
            mock_session.get = mock.AsyncMock(
                return_value=make_response(status_code=200, content=CSV_BYTES)
            )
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


class TestDownloadEodErrors:
    async def test_transport_error_maps_to_failed(self, udiff_date):
        url = "https://nse.com/test/shortselling.csv"
        mock_urls = {FileKey.CM_SHORT_SELLING: url}
        mock_session = make_mock_session(error="connect")
        async with NSESession(client=mock_session) as session:
            service = DownloadService(session=session, calendar=_FakeCalendar())
            with mock.patch.object(NSEUrlBuilder, "build_urls", return_value=mock_urls):
                summary = await service.download_eod(trade_date=udiff_date)

        assert len(summary.results) == 1
        r = summary.results[0]
        assert r.status == DownloadStatus.FAILED
        assert r.error is not None
        assert "Connection error" in r.error
