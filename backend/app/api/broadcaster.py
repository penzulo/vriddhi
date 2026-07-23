"""Redis Pub/Sub → WebSocket bridge for pipeline job progress."""

import asyncio
import logging
from contextlib import suppress
from typing import Any

from fastapi import WebSocket
from redis.asyncio import Redis

logger = logging.getLogger(__name__)


class PipelineBroadcaster:
    """Subscribes to ``pipeline:*`` Redis channels and forwards messages
    to all connected WebSocket clients.

    Usage::

        broadcaster = PipelineBroadcaster(redis)
        task = asyncio.create_task(broadcaster.run())
        # ...
        task.cancel()
        await broadcaster.cleanup()
    """

    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        self._pubsub = redis.pubsub()
        self.connections: set[WebSocket] = set()

    async def run(self) -> None:
        """Listen on ``pipeline:*`` and broadcast to all WS connections."""
        await self._pubsub.psubscribe("pipeline:*")
        logger.info("PipelineBroadcaster subscribed to pipeline:*")
        try:
            async for message in self._pubsub.listen():
                if message["type"] == "pmessage":
                    data: Any = message["data"]
                    if isinstance(data, bytes):
                        data = data.decode()
                    await self._broadcast(data)
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("PipelineBroadcaster crashed")

    async def _broadcast(self, payload: str) -> None:
        dead: set[WebSocket] = set()
        for ws in self.connections:
            try:
                # Send as text — payload is already JSON from the publisher.
                await ws.send_text(payload)
            except Exception:
                dead.add(ws)
        if dead:
            self.connections -= dead

    async def cleanup(self) -> None:
        with suppress(Exception):
            await self._pubsub.close()
