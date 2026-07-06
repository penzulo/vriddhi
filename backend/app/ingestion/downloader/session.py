import logging
from types import TracebackType
from typing import Self

from curl_cffi.requests import AsyncSession
from curl_cffi.requests.exceptions import ConnectionError, HTTPError

from app.ingestion.downloader.url_builder import COOKIE_SEED_URLS

logger = logging.getLogger(__name__)

_DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.nseindia.com/",
    "X-Requested-With": "XMLHttpRequest",
}
"""
Browser-like headers required by NSE's anti-scraping layer.
Requests without these return 403 regardless of cookie state.
"""

_DEFAULT_TIMEOUT: float = 30.0


class NSESession:
    """
    Async context manager wrapping a long-lived ``curl_cffi``
    ``AsyncSession`` with Chrome impersonation for NSE's Akamai
    bot-detection layer.

    Usage::

        async with NSESession() as session:
            response = await session.client.get(url)

        # or with a pre-built client (tests):
        async with NSESession(client=mock_client) as session:
            ...

    The session is not request-scoped. Create once per pipeline run
    (backfill script) or once per process (FastAPI lifespan).
    """

    def __init__(
        self: Self,
        *,
        timeout: float = _DEFAULT_TIMEOUT,
        client: AsyncSession | None = None,
    ) -> None:
        self._timeout = timeout
        self._injected_client = client
        self._client: AsyncSession | None = None

    @property
    def client(self: Self) -> AsyncSession:
        """
        The live ``AsyncSession``. Only valid inside the async context manager.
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
        Hits the seed URLs in sequence — NSE requires a valid session
        before archive URLs will respond.
        Errors here are logged; the caller decides whether to retry.
        """
        logger.debug("Refreshing NSE session cookies.")
        await self._acquire_cookies()
        logger.debug("NSE session cookies refreshed")

    async def __aenter__(self: Self) -> Self:
        if self._injected_client is not None:
            self._client = self._injected_client
        else:
            self._client = AsyncSession(
                impersonate="chrome120",
                headers=_DEFAULT_HEADERS,
                timeout=self._timeout,
            )
        await self._acquire_cookies()
        return self

    async def __aexit__(
        self: Self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._injected_client is None and self._client is not None:
            await self._client.close()
        self._client = None

    async def _acquire_cookies(self) -> None:
        """
        Hits ``COOKIE_SEED_URLS`` in order to establish a valid NSE session.

        NSE requires a visit to the main page or an API endpoint before
        archive URLs will respond.  If all seeds return 403 (e.g. Akamai
        bot-detection), a warning is logged and the caller proceeds anyway
        — individual download requests may still succeed, and the fetcher's
        ``_MAX_COOKIE_REFRESHES`` retry logic handles per-URL 403s.
        """
        if self._client is None:
            raise RuntimeError("_acquire_cookies called before client was created.")

        all_blocked = True

        for url in COOKIE_SEED_URLS:
            try:
                response = await self._client.get(url)
                response.raise_for_status()
                logger.debug(
                    "Cookie seed request OK.",
                    extra={"url": url, "status": response.status_code},
                )
                all_blocked = False
            except HTTPError as exc:
                logger.warning(
                    "Cookie seed request returned non-2xx (%s) — URL: %s | "
                    "response_headers: %s | body_preview: %.500s",
                    exc.response.status_code if exc.response else "?",
                    url,
                    dict(exc.response.headers) if exc.response else {},
                    exc.response.text if exc.response else "",
                )
            except ConnectionError as exc:
                logger.warning(
                    "Cookie seed request failed (connection error) — URL: %s | error: %s",
                    url,
                    exc,
                )

        if all_blocked:
            logger.warning(
                "All cookie seed requests blocked — proceeding without session cookies. "
                "Download requests may also return 403."
            )
