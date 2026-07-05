from collections.abc import Iterator
from http import HTTPStatus

import httpx
import pytest


def make_response(
    *,
    status_code: int = HTTPStatus.OK,
    content: bytes = b"",
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """
    Constructs a minimal ``httpx.Response`` for use in mock handlers.
    """
    return httpx.Response(
        status_code=status_code,
        content=content,
        headers=headers or {},
    )


def make_handler(responses: list[httpx.Response]):
    """
    Returns an ``httpx.MockTransport``-compatible handler that replays
    ``responses`` in order, one per request.

    Raises ``StopIteration`` if more requests are made than responses provided —
    this is intentional: a test that makes unexpected extra requests should fail
    loudly rather than silently return a default.
    """
    iterator: Iterator[httpx.Response] = iter(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        try:
            return next(iterator)
        except StopIteration:
            raise RuntimeError(
                f"MockTransport exhausted - test provided {len(responses)} responses "
                f"but more requests were made. Check SEED_COUNT and retry sequence math."
            ) from None

    return handler


def make_transport(responses: list[httpx.Response]) -> httpx.MockTransport:
    """
    Convenience wrapper — constructs a ``MockTransport`` from a response list.
    """
    return httpx.MockTransport(make_handler(responses))


# ---------------------------------------------------------------------------
# Fixtures — session-scoped transports for simple cases
# ---------------------------------------------------------------------------


@pytest.fixture
def ok_bytes() -> bytes:
    """
    Minimal valid response body for a successful file fetch.
    """
    return b"DATE,SYMBOL,OPEN,HIGH,LOW,CLOSE\n20260306,RELIANCE,1400,1450,1390,1430\n"


@pytest.fixture
def ok_transport(ok_bytes: bytes) -> httpx.MockTransport:
    """
    Transport that returns HTTP 200 with ``ok_bytes`` for every request.
    Suitable for session cookie seed requests + one successful file fetch.
    """
    return httpx.MockTransport(
        lambda _: make_response(status_code=200, content=ok_bytes)
    )


@pytest.fixture
def not_found_transport() -> httpx.MockTransport:
    """
    Transport that always returns HTTP 404.
    """
    return httpx.MockTransport(lambda _: make_response(status_code=404))


@pytest.fixture
def timeout_transport() -> httpx.MockTransport:
    """
    Transport that always raises ``httpx.ReadTimeout``.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Read timed out.", request=request)

    return httpx.MockTransport(handler)


@pytest.fixture
def connect_error_transport() -> httpx.MockTransport:
    """
    Transport that always raises ``httpx.ConnectError``.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused.", request=request)

    return httpx.MockTransport(handler)
