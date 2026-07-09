from http import HTTPStatus

import pytest
from curl_cffi.requests.exceptions import ConnectionError, Timeout

from app.core.exceptions import FetchError
from app.ingestion.downloader.fetcher import FileFetcher
from tests.fixtures.http import make_mock_session, make_response

TEST_URL = "https://nsearchives.nseindia.com/content/test/file.csv"
OK_BYTES = b"DATE,SYMBOL,OPEN,HIGH,LOW,CLOSE\n20260306,RELIANCE,1400,1450,1390,1430\n"


class TestFetchSuccess:
    async def test_returns_response_bytes(self) -> None:
        mock = make_mock_session(
            responses=[make_response(status_code=200, content=OK_BYTES)]
        )
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(url=TEST_URL)
        assert result == OK_BYTES

    async def test_extra_headers_do_not_affect_return_value(self) -> None:
        mock = make_mock_session(
            responses=[make_response(status_code=200, content=OK_BYTES)]
        )
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(
            url=TEST_URL,
            extra_headers={"Referer": "https://www.nseindia.com/market-data/etf"},
        )
        assert result == OK_BYTES

    async def test_empty_response_body(self) -> None:
        mock = make_mock_session(
            responses=[make_response(status_code=200, content=b"")]
        )
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(url=TEST_URL)
        assert result == b""


class TestFetch404:
    async def _make_mock(self) -> FileFetcher:
        mock = make_mock_session(responses=[make_response(status_code=404)])
        return FileFetcher(session=mock)

    async def test_raises_fetch_error_immediately(self) -> None:
        fetcher = await self._make_mock()
        with pytest.raises(FetchError) as exc_info:
            await fetcher.fetch(url=TEST_URL)
        assert exc_info.value.status_code == HTTPStatus.NOT_FOUND

    async def test_404_does_not_retry(self) -> None:
        fetcher = await self._make_mock()
        with pytest.raises(FetchError):
            await fetcher.fetch(url=TEST_URL)

    async def test_fetch_error_contains_url(self) -> None:
        fetcher = await self._make_mock()
        with pytest.raises(FetchError) as exc_info:
            await fetcher.fetch(url=TEST_URL)
        assert TEST_URL in str(exc_info.value)


class TestFetch403:
    async def test_triggers_cookie_refresh_and_succeeds(self) -> None:
        content = b"DATE,SYMBOL\n20260306,RELIANCE\n"
        mock = make_mock_session(
            responses=[
                make_response(status_code=HTTPStatus.FORBIDDEN),
                make_response(status_code=HTTPStatus.OK, content=content),
            ]
        )
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(url=TEST_URL)
        assert result == content
        mock.refresh_cookies.assert_awaited_once()

    async def test_persistent_403_raises_fetch_error(self) -> None:
        mock = make_mock_session(
            responses=[
                make_response(status_code=HTTPStatus.FORBIDDEN),
                make_response(status_code=HTTPStatus.FORBIDDEN),
            ]
        )
        fetcher = FileFetcher(session=mock)
        with pytest.raises(FetchError) as exc_info:
            await fetcher.fetch(url=TEST_URL)
        assert exc_info.value.status_code == HTTPStatus.FORBIDDEN


class TestFetchRetryOnStatus:
    async def test_500_then_succeeds(self) -> None:
        content = b"ok"
        mock = make_mock_session(
            responses=[
                make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR),
                make_response(status_code=HTTPStatus.OK, content=content),
            ]
        )
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(url=TEST_URL)
        assert result == content

    async def test_429_then_succeeds(self) -> None:
        content = b"ok"
        mock = make_mock_session(
            responses=[
                make_response(status_code=HTTPStatus.TOO_MANY_REQUESTS),
                make_response(status_code=HTTPStatus.OK, content=content),
            ]
        )
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(url=TEST_URL)
        assert result == content

    async def test_exhausted_retries_raises_fetch_error(self) -> None:
        mock = make_mock_session(
            responses=[make_response(status_code=HTTPStatus.INTERNAL_SERVER_ERROR)] * 4
        )
        fetcher = FileFetcher(session=mock)
        with pytest.raises(FetchError) as exc_info:
            await fetcher.fetch(url=TEST_URL)
        assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


class TestFetchTimeout:
    async def test_timeout_then_succeeds(self) -> None:
        content = b"ok"
        ok_resp = make_response(status_code=HTTPStatus.OK, content=content)
        call_count = 0

        mock = make_mock_session()

        async def custom_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Timeout("Timed out")
            return ok_resp

        mock.client.get = custom_get
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(url=TEST_URL)
        assert result == content

    async def test_persistent_timeout_raises_fetch_error(self) -> None:
        mock = make_mock_session(error="timeout")
        fetcher = FileFetcher(session=mock)
        with pytest.raises(FetchError) as exc_info:
            await fetcher.fetch(url=TEST_URL)
        assert "Timeout" in exc_info.value.reason


class TestFetchTransportError:
    async def test_connect_error_then_succeeds(self) -> None:
        content = b"ok"
        ok_resp = make_response(status_code=HTTPStatus.OK, content=content)
        call_count = 0

        mock = make_mock_session()

        async def custom_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("Connection refused")
            return ok_resp

        mock.client.get = custom_get
        fetcher = FileFetcher(session=mock)
        result = await fetcher.fetch(url=TEST_URL)
        assert result == content

    async def test_persistent_connect_error_raises_fetch_error(self) -> None:
        mock = make_mock_session(error="connect")
        fetcher = FileFetcher(session=mock)
        with pytest.raises(FetchError) as exc_info:
            await fetcher.fetch(url=TEST_URL)
        assert "Connection error" in exc_info.value.reason


class TestFetchKeywordOnly:
    async def test_url_must_be_keyword(self) -> None:
        mock = make_mock_session(responses=[make_response(status_code=200)])
        fetcher = FileFetcher(session=mock)
        with pytest.raises(TypeError):
            await fetcher.fetch(TEST_URL)  # type: ignore[arg-type]
