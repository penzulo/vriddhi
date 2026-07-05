from http import HTTPStatus

import httpx
import pytest

from app.core.exceptions import FetchError
from app.ingestion.downloader.fetcher import FileFetcher
from app.ingestion.downloader.session import NSESession
from tests.fixtures.http import make_response, make_transport

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

# NSESession.__aenter__ fires exactly two seed requests (BASE_MAIN + /all-reports)
# before any real fetch. Every response sequence must account for these first.
SEED_COUNT = 2

TEST_URL = "https://nsearchives.nseindia.com/content/test/file.csv"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def file_bytes() -> bytes:
    return b"DATE,SYMBOL\n20260306,RELIANCE\n"


# ---------------------------------------------------------------------------
# TestFetchSuccess
# ---------------------------------------------------------------------------


class TestFetchSuccess:
    @pytest.mark.asyncio
    async def test_returns_response_bytes(self, file_bytes: bytes) -> None:
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=file_bytes),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(url=TEST_URL)
        assert result is not None, "fetch() returned None on a 200 response."
        assert result == file_bytes, f"fetch() returned unexpected bytes: {result!r}"

    @pytest.mark.asyncio
    async def test_extra_headers_do_not_affect_return_value(
        self, file_bytes: bytes
    ) -> None:
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=file_bytes),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(
                url=TEST_URL,
                extra_headers={"Referer": "https://www.nseindia.com/market-data/etf"},
            )
        assert result is not None, (
            "fetch() returned None when extra_headers were passed."
        )
        assert result == file_bytes, (
            f"extra_headers changed the return value unexpectedly: {result!r}"
        )

    @pytest.mark.asyncio
    async def test_empty_response_body_returned_as_empty_bytes(self) -> None:
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=b""),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(url=TEST_URL)
        assert result == b"", (
            f"Expected empty bytes for empty 200 response, got {result!r}"
        )


# ---------------------------------------------------------------------------
# TestFetch404
# ---------------------------------------------------------------------------


class TestFetch404:
    @pytest.mark.asyncio
    async def test_raises_fetch_error_immediately(self) -> None:
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.NOT_FOUND),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(FetchError) as exc_info:
                await fetcher.fetch(url=TEST_URL)
        assert exc_info.value.status_code == HTTPStatus.NOT_FOUND, (
            f"Expected FetchError with status_code=404, got {exc_info.value.status_code}"
        )

    @pytest.mark.asyncio
    async def test_404_does_not_retry(self) -> None:
        # Only one 404 provided — StopIteration from the transport signals
        # an unexpected retry fired, failing the test.
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.NOT_FOUND),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(FetchError):
                await fetcher.fetch(url=TEST_URL)

    @pytest.mark.asyncio
    async def test_fetch_error_contains_url(self) -> None:
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.NOT_FOUND),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(FetchError) as exc_info:
                await fetcher.fetch(url=TEST_URL)
        assert TEST_URL in str(exc_info.value), (
            f"FetchError message should contain the URL. Got: {exc_info.value!r}"
        )


# ---------------------------------------------------------------------------
# TestFetch403
# ---------------------------------------------------------------------------


class TestFetch403:
    @pytest.mark.asyncio
    async def test_403_triggers_cookie_refresh_and_succeeds(
        self, file_bytes: bytes
    ) -> None:
        # seed x2 → 403 → seed x2 (refresh) → 200
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.FORBIDDEN),
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.OK, content=file_bytes),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(url=TEST_URL)
        assert result is not None, "fetch() returned None after 403 + cookie refresh."
        assert result == file_bytes, (
            f"Expected file_bytes after cookie refresh, got {result!r}"
        )

    @pytest.mark.asyncio
    async def test_persistent_403_raises_fetch_error(self) -> None:
        # 403 persists after every cookie refresh — should exhaust retries.
        seed = [make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)]
        forbidden = make_response(status_code=HTTPStatus.FORBIDDEN)
        transport = make_transport(
            [
                *seed,
                forbidden,
                *seed,
                forbidden,
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(FetchError) as exc_info:
                await fetcher.fetch(url=TEST_URL)
        assert exc_info.value.status_code == HTTPStatus.FORBIDDEN, (
            "Expected FetchError with status_code=403, "
            f"got {exc_info.value.status_code}"
        )


# ---------------------------------------------------------------------------
# TestFetchRetryOnStatus
# ---------------------------------------------------------------------------


class TestFetchRetryOnStatus:
    @pytest.mark.asyncio
    async def test_500_retried_then_succeeds(self, file_bytes: bytes) -> None:
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR),
                make_response(status_code=HTTPStatus.OK, content=file_bytes),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(url=TEST_URL)
        assert result is not None, "fetch() returned None after 500 + retry."
        assert result == file_bytes, (
            f"Expected file_bytes after 500 retry, got {result!r}"
        )

    @pytest.mark.asyncio
    async def test_429_retried_then_succeeds(self, file_bytes: bytes) -> None:
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.TOO_MANY_REQUESTS),
                make_response(status_code=HTTPStatus.OK, content=file_bytes),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(url=TEST_URL)
        assert result is not None, "fetch() returned None after 429 + retry."
        assert result == file_bytes, (
            f"Expected file_bytes after 429 retry, got {result!r}"
        )

    @pytest.mark.asyncio
    async def test_exhausted_retries_raises_fetch_error(self) -> None:
        # NSE_MAX_RETRIES=3 means 4 total attempts, all returning 500.
        transport = make_transport(
            [
                *[make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)],
                make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR),
                make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR),
                make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR),
                make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR),
            ]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(FetchError) as exc_info:
                await fetcher.fetch(url=TEST_URL)
        assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR, (
            f"Expected FetchError with status_code=500, got {exc_info.value.status_code}"
        )


# ---------------------------------------------------------------------------
# TestFetchTimeout
# ---------------------------------------------------------------------------


class TestFetchTimeout:
    @pytest.mark.asyncio
    async def test_timeout_then_success(self, file_bytes: bytes) -> None:

        class _Handler:
            def __init__(self) -> None:
                self._calls = 0

            def __call__(self, request: httpx.Request) -> httpx.Response:
                self._calls += 1
                if self._calls <= SEED_COUNT:
                    return make_response(status_code=HTTPStatus.OK)
                if self._calls == SEED_COUNT + 1:
                    raise httpx.ReadTimeout("Timed out.", request=request)
                return make_response(status_code=HTTPStatus.OK, content=file_bytes)

        async with NSESession(transport=httpx.MockTransport(_Handler())) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(url=TEST_URL)
        assert result is not None, "fetch() returned None after timeout + retry."
        assert result == file_bytes, (
            f"Expected file_bytes after timeout retry, got {result!r}"
        )

    @pytest.mark.asyncio
    async def test_persistent_timeout_raises_fetch_error(self) -> None:

        class _Handler:
            def __init__(self) -> None:
                self._calls = 0

            def __call__(self, request: httpx.Request) -> httpx.Response:
                self._calls += 1
                if self._calls <= SEED_COUNT:
                    return make_response(status_code=HTTPStatus.OK)
                raise httpx.ReadTimeout("Timed out.", request=request)

        async with NSESession(transport=httpx.MockTransport(_Handler())) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(FetchError) as exc_info:
                await fetcher.fetch(url=TEST_URL)
        assert exc_info.value.status_code is None, (
            f"Timeout FetchError should have no status_code, "
            f"got {exc_info.value.status_code}"
        )
        assert "Timeout" in exc_info.value.reason, (
            f"Expected 'Timeout' in FetchError.reason, got {exc_info.value.reason!r}"
        )


# ---------------------------------------------------------------------------
# TestFetchTransportError
# ---------------------------------------------------------------------------


class TestFetchTransportError:
    @pytest.mark.asyncio
    async def test_connect_error_retried_then_succeeds(self, file_bytes: bytes) -> None:

        class _Handler:
            def __init__(self) -> None:
                self._calls = 0

            def __call__(self, request: httpx.Request) -> httpx.Response:
                self._calls += 1
                if self._calls <= SEED_COUNT:
                    return make_response(status_code=HTTPStatus.OK)
                if self._calls == SEED_COUNT + 1:
                    raise httpx.ConnectError("Connection refused.", request=request)
                return make_response(status_code=HTTPStatus.OK, content=file_bytes)

        async with NSESession(transport=httpx.MockTransport(_Handler())) as session:
            fetcher = FileFetcher(session=session)
            result = await fetcher.fetch(url=TEST_URL)
        assert result is not None, "fetch() returned None after ConnectError + retry."
        assert result == file_bytes, (
            f"Expected file_bytes after ConnectError retry, got {result!r}"
        )

    @pytest.mark.asyncio
    async def test_persistent_connect_error_raises_fetch_error(self) -> None:

        class _Handler:
            def __init__(self) -> None:
                self._calls = 0

            def __call__(self, request: httpx.Request) -> httpx.Response:
                self._calls += 1
                if self._calls <= SEED_COUNT:
                    return make_response(status_code=HTTPStatus.OK)
                raise httpx.ConnectError("Connection refused.", request=request)

        async with NSESession(transport=httpx.MockTransport(_Handler())) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(FetchError) as exc_info:
                await fetcher.fetch(url=TEST_URL)
        assert "Transport error" in exc_info.value.reason, (
            f"Expected 'Transport error' in FetchError.reason, "
            f"got {exc_info.value.reason!r}"
        )


# ---------------------------------------------------------------------------
# TestFetchKeywordOnly
# ---------------------------------------------------------------------------


class TestFetchKeywordOnly:
    @pytest.mark.asyncio
    async def test_url_must_be_keyword(self) -> None:
        transport = make_transport(
            [make_response(status_code=HTTPStatus.OK) for _ in range(SEED_COUNT)]
        )
        async with NSESession(transport=transport) as session:
            fetcher = FileFetcher(session=session)
            with pytest.raises(TypeError):
                await fetcher.fetch(TEST_URL)  # ty:ignore[missing-argument, too-many-positional-arguments]
