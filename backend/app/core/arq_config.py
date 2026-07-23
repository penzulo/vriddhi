import asyncio
from typing import Any, Literal, cast

from arq.connections import RedisSettings
from pydantic import BaseModel
from redis.asyncio import Redis

from app.core.config import settings

REDIS_SETTINGS = RedisSettings(
    host=settings.REDIS_URL.host or "localhost",
    port=settings.REDIS_URL.port or 6379,
    password=settings.REDIS_URL.password or None,
    database=int((settings.REDIS_URL.path or "/0").lstrip("/")),
)


class _StatusMessage(BaseModel):
    type: Literal["status_change"] = "status_change"
    job_id: str
    status: str
    trade_date: str
    error: str | None = None


class _ProgressMessage(BaseModel):
    type: Literal["progress"] = "progress"
    job_id: str
    trade_date: str
    file_key: str
    status: str
    rows_inserted: int = 0


class JobContext:
    """Typed wrapper around arq's untyped ``ctx`` dict.

    Provides type-safe access to Redis, job metadata, and convenience
    methods for cancellation checks and progress publishing.
    """

    def __init__(self, ctx: dict[str, Any]) -> None:
        self._ctx = ctx

    @property
    def redis(self) -> Redis:
        return cast(Redis, self._ctx["redis"])

    @property
    def job_id(self) -> str:
        return cast(str, self._ctx["job_id"])

    async def publish_progress(
        self, trade_date: str, file_key: str, status: str, rows_inserted: int
    ) -> None:
        msg = _ProgressMessage(
            job_id=self.job_id,
            trade_date=trade_date,
            file_key=file_key,
            status=status,
            rows_inserted=rows_inserted,
        )
        await self.redis.publish(
            f"pipeline:job:{self.job_id}:progress",
            msg.model_dump_json(),
        )

    async def publish_status(
        self, status: str, trade_date: str, error: str | None = None
    ) -> None:
        msg = _StatusMessage(
            job_id=self.job_id,
            status=status,
            trade_date=trade_date,
            error=error,
        )
        await self.redis.publish(
            f"pipeline:job:{self.job_id}:status",
            msg.model_dump_json(),
        )

    async def wait_if_paused(self) -> None:
        """Block while the job is paused.

        ``asyncio.sleep(1)`` is both the polling interval and the
        cancellation delivery point — if ``task.cancel()`` fires,
        ``CancelledError`` is injected at that ``await``.
        """
        while await self.redis.exists(f"pipeline:pause:{self.job_id}"):
            await asyncio.sleep(1)
