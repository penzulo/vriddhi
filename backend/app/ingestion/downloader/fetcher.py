import asyncio
import logging
from http import HTTPStatus as status
from typing import Final, Self

from curl_cffi.requests.exceptions import ConnectionError, Timeout

from app.core.config import settings
from app.core.exceptions import FetchError
from app.ingestion.downloader.session import NSESession

_MAX_COOKIE_REFRESHES: Final = 1

logger = logging.getLogger(__name__)


class FileFetcher:
    """
    Fetches a single URL and returns the raw response bytes.

    Handles:
      - Exponential backoff retry on transient HTTP errors and transport failures.
      - 403 → triggers ``session.refresh_cookies()`` and retries once.
      - 404 → raises ``FetchError`` immediately (no retry — file does not exist).

    Usage::

        fetcher = FileFetcher(session=session, config=FetchConfig())
        data = await fetcher.fetch(url="https://...", extra_headers={"Referer": "..."})
    """

    def __init__(self: Self, *, session: NSESession) -> None:
        self._session = session
        self._max_retries = settings.NSE_MAX_RETRIES
        self._backoff_base = settings.NSE_BACKOFF_BASE
        self._retry_on_status = frozenset(
            {
                status.TOO_MANY_REQUESTS,
                status.INTERNAL_SERVER_ERROR,
                status.BAD_GATEWAY,
                status.SERVICE_UNAVAILABLE,
                status.GATEWAY_TIMEOUT,
            }
        )

    async def fetch(
        self: Self, *, url: str, extra_headers: dict[str, str] | None = None
    ) -> bytes:
        """
        Fetches ``url`` and returns the response body as bytes.

        Parameters
        ----------
        url:
            Fully-formed URL to GET.
        extra_headers:
            Per-request headers merged on top of the session's default headers.
            Used for the ETF endpoint which requires a specific ``Referer``.

        Raises
        ------
        FetchError
            If the URL cannot be fetched after all retries are exhausted,
            or immediately on HTTP 404.
        """
        headers = extra_headers or {}
        last_exc: Exception | None = None
        cookie_refreshes = 0

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._session.client.get(url, headers=headers)

                if response.status_code == status.NOT_FOUND:
                    raise FetchError(
                        url=url,
                        reason="Not found (HTTP 404)",
                        status_code=response.status_code,
                    )

                if response.status_code == status.FORBIDDEN:
                    if cookie_refreshes >= _MAX_COOKIE_REFRESHES:
                        raise FetchError(
                            url=url,
                            reason="HTTP 403 persisted after cookie refresh.",
                            status_code=status.FORBIDDEN,
                        )

                    logger.warning("HTTP 403 - refreshing cookies.", extra={"url": url})
                    await self._session.refresh_cookies()
                    cookie_refreshes += 1
                    continue

                if response.status_code in self._retry_on_status:
                    logger.warning(
                        "Retryable HTTP status",
                        extra={
                            "url": url,
                            "status": response.status_code,
                            "attempt": attempt,
                        },
                    )
                    last_exc = FetchError(
                        url=url,
                        reason=f"HTTP {response.status_code}",
                        status_code=response.status_code,
                    )
                    await self._backoff(attempt=attempt)
                    continue

                response.raise_for_status()
                logger.debug(
                    "Fetch OK.",
                    extra={
                        "url": url,
                        "bytes": len(response.content),
                        "attempt": attempt,
                    },
                )

                return response.content
            except FetchError:
                raise  # Maybe 404 - propagate immediately without retry.

            except Timeout as exc:
                logger.warning(
                    "Fetch timed out",
                    extra={"url": url, "attempt": attempt, "error": str(exc)},
                )
                last_exc = FetchError(url=url, reason=f"Timeout: {exc}")
                await self._backoff(attempt=attempt)

            except ConnectionError as exc:
                logger.warning(
                    "Connection error on fetch.",
                    extra={"url": url, "attempt": attempt, "error": str(exc)},
                )
                last_exc = FetchError(url=url, reason=f"Connection error: {exc}")
                await self._backoff(attempt=attempt)

        raise last_exc or FetchError(url=url, reason="Exhausted retries.")

    async def _backoff(self: Self, *, attempt: int) -> None:
        """
        Sleeps for `backoff_base ** attempt` seconds, capped at 60s.
        """
        delay = min(self._backoff_base**attempt, 60.0)
        logger.debug("Backing off.", extra={"delay_seconds": delay, "attempt": attempt})
        await asyncio.sleep(delay)
