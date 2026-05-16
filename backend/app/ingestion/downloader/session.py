import logging
from types import TracebackType
from typing import Self

import httpx

from app.ingestion.downloader.url_builder import COOKIE_SEED_URLS

logger = logging.getLogger(__name__)

_DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}
"""
Browser-like headers required by NSE's anti-scraping layer.
Requests without these return 403 regardless of cookie state.
"""

_DEFAULT_TIMEOUT = httpx.Timeout(timeout=30.0, connect=10.0)
_DEFAULT_LIMITS = httpx.Limits(max_connections=20, max_keepalive_connections=10)


class NSESession:
    """
    Async context manager wrapping a long-lived ``httpx.AsyncClient``
    with NSE cookie management.

    Usage::

        async with NSESession() as session:
            response = await session.client.get(url)

        # or with custom transport (tests):
        async with NSESession(transport=httpx.MockTransport(handler)) as session:
            ...

    The session is not request-scoped. Create once per pipeline run
    (backfill script) or once per process (FastAPI lifespan).
    """

    def __init__(
        self: Self,
        *,
        timeout: httpx.Timeout = _DEFAULT_TIMEOUT,
        limits: httpx.Limits = _DEFAULT_LIMITS,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._timeout = timeout
        self._limits = limits
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self: Self) -> httpx.AsyncClient:
        """
        The live `httpx.AsyncClient`. Only valid inside the async context manager.
        The fetcher uses this directly to issue HTTP requests.
        """
        if self._client is None:
            raise RuntimeError(
                "NSESession.client accessed outside of async context manager. "
                "use `async with NSESession() as session`."
            )
        return self._client

    async def refresh_cookies(self: Self) -> None:
        """
        Re-acquire NSE session cookies. Called by the fetcher on HTTP 403.
        Hits the two seed URLs in sequence — NSE requires both for a valid session.
        Errors here are logged and re-raised; the fetcher decides whether to retry.
        """
        logger.debug("Refreshing NSE session cookies.")
        await self._acquire_cookies()
        logger.debug("NSE session cookies refreshed")

    async def __aenter__(self: Self) -> Self:
        self._client = httpx.AsyncClient(
            headers=_DEFAULT_HEADERS,
            timeout=self._timeout,
            limits=self._limits,
            follow_redirects=True,
            transport=self._transport,
        )
        await self._acquire_cookies()
        return self

    async def __aexit__(
        self: Self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _acquire_cookies(self) -> None:
        """
        Hits ``COOKIE_SEED_URLS`` in order to establish a valid NSE session.
        NSE requires a visit to the main page and then /all-reports before
        any archive URL will respond with 200.
        """
        if self._client is None:
            raise RuntimeError("_acquire_cookies called before client was created.")

        for url in COOKIE_SEED_URLS:
            try:
                response = await self._client.get(url)
                response.raise_for_status()
                logger.debug(
                    "Cookie seed request OK.",
                    extra={"url": url, "status": response.status_code},
                )
            except httpx.HTTPStatusError as exc:
                logger.warning(
                    "Cookie seed request returned non-2xx",
                    extra={"url": url, "status": exc.response.status_code},
                )
                raise
            except httpx.TransportError as exc:
                logger.warning(
                    "Cookie seed request failed (transport error).",
                    extra={"url": url, "error": str(exc)},
                )
                raise
