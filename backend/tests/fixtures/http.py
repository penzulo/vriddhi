from http import HTTPStatus
from unittest.mock import AsyncMock

import pytest
from curl_cffi.requests import Response
from curl_cffi.requests.exceptions import ConnectionError, Timeout


def make_response(
    *,
    status_code: int = HTTPStatus.OK,
    content: bytes = b"",
    headers: dict[str, str] | None = None,
) -> Response:
    """
    Constructs a minimal ``curl_cffi.requests.Response`` for use in tests.

    The response is built via ``__new__`` to avoid curl's native-curl
    constructor requirements.  All fields needed by the fetcher and
    session code are set manually.
    """
    r = Response.__new__(Response)
    r.status_code = status_code
    r.content = content
    r._content = content
    r.ok = 200 <= status_code < 300
    r.headers = headers or {}
    r.encoding = "utf-8"
    r.reason = {200: "OK", 403: "Forbidden", 404: "Not Found"}.get(
        status_code, "Error"
    )
    return r


def make_mock_session(
    *,
    responses: list[Response] | None = None,
    error: str | None = None,
) -> AsyncMock:
    """
    Build a mocked ``NSESession`` that bypasses real cookie acquisition.

    The returned mock has a ``.client.get`` method configured to either:

    * return ``responses`` in sequence, or
    * raise ``Timeout`` / ``ConnectionError`` (if ``error`` is set), or
    * return a 200 ``make_response()`` for every call (default).

    ``.refresh_cookies()`` is a no-op ``AsyncMock``.
    """
    mock = AsyncMock()
    mock_client = AsyncMock()

    if error == "timeout":
        async def side_effect(*args, **kwargs):
            raise Timeout("Timed out")
    elif error == "connect":
        async def side_effect(*args, **kwargs):
            raise ConnectionError("Connection refused")
    elif responses is not None:
        it = iter(responses)

        async def side_effect(*args, **kwargs):
            try:
                return next(it)
            except StopIteration:
                msg = (
                    "Mock session responses exhausted — test provided "
                    f"{len(responses)} responses but more requests were made."
                )
                raise RuntimeError(msg) from None
    else:
        async def side_effect(*args, **kwargs):
            return make_response(status_code=200, content=b"ok")

    mock_client.get = side_effect
    mock.get = side_effect  # NSESession stores mock as self._client; self._client.get() is used directly
    mock.client = mock_client
    mock.refresh_cookies = AsyncMock()
    return mock


# ---------------------------------------------------------------------------
# Fixtures — session-scoped mocks for common scenarios
# ---------------------------------------------------------------------------


@pytest.fixture
def ok_bytes() -> bytes:
    """
    Minimal valid response body for a successful file fetch.
    """
    return b"DATE,SYMBOL,OPEN,HIGH,LOW,CLOSE\n20260306,RELIANCE,1400,1450,1390,1430\n"


@pytest.fixture
def ok_mock(ok_bytes: bytes) -> AsyncMock:
    """
    Mock session that returns HTTP 200 with ``ok_bytes`` for every request.
    Suitable for tests that need a working session and don't care about
    seed request details.
    """
    return make_mock_session(
        responses=[make_response(status_code=200, content=ok_bytes)]
    )


@pytest.fixture
def not_found_mock() -> AsyncMock:
    """
    Mock session that always returns HTTP 404.
    """
    return make_mock_session(responses=[make_response(status_code=404)])


@pytest.fixture
def timeout_mock() -> AsyncMock:
    """
    Mock session whose ``.client.get`` always raises ``Timeout``.
    """
    return make_mock_session(error="timeout")


@pytest.fixture
def connect_error_mock() -> AsyncMock:
    """
    Mock session whose ``.client.get`` always raises ``ConnectionError``.
    """
    return make_mock_session(error="connect")
