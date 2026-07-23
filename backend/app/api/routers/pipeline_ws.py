"""WebSocket endpoint for real-time pipeline job updates."""

import json
import logging
from typing import cast

from arq import ArqRedis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter

from app.api.broadcaster import PipelineBroadcaster
from app.api.schemas.ws import (
    WsCancel,
    WsClientMessage,
    WsPause,
    WsResume,
    WsSubscribe,
)

logger = logging.getLogger(__name__)

# TypeAdapter is the correct Pydantic v2 API for validating Annotated type aliases
# (including discriminated unions).  WsClientMessage is not a BaseModel subclass —
# it is an Annotated[..., Field(discriminator="action")] expression, so
# WsClientMessage.model_validate() does not exist at runtime.
_CLIENT_MSG = TypeAdapter(WsClientMessage)

router = APIRouter()


@router.websocket("/ws")
async def pipeline_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    logger.info("WebSocket connected")

    broadcaster: PipelineBroadcaster = cast(
        PipelineBroadcaster, websocket.app.state.broadcaster
    )
    arq_pool: ArqRedis = cast(ArqRedis, websocket.app.state.arq_pool)

    broadcaster.connections.add(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
                msg = _CLIENT_MSG.validate_python(data)
            except (json.JSONDecodeError, ValueError, TypeError) as exc:
                logger.warning("Invalid WS message: %s", exc)
                await websocket.send_json(
                    {"type": "error", "detail": f"Invalid message: {exc}"}
                )
                continue

            match msg:
                case WsCancel():
                    logger.info("Cancel request for job %s", msg.job_id)
                    await arq_pool.cancel_job(msg.job_id)
                    await websocket.send_json(
                        {
                            "type": "cancel_ack",
                            "job_id": msg.job_id,
                            "detail": "Cancel requested",
                        }
                    )
                case WsPause():
                    logger.info("Pause request for job %s", msg.job_id)
                    await broadcaster._redis.set(f"pipeline:pause:{msg.job_id}", "1")
                    await websocket.send_json(
                        {
                            "type": "pause_ack",
                            "job_id": msg.job_id,
                            "detail": "Pause requested",
                        }
                    )
                case WsResume():
                    logger.info("Resume request for job %s", msg.job_id)
                    await broadcaster._redis.delete(f"pipeline:pause:{msg.job_id}")
                    await websocket.send_json(
                        {
                            "type": "resume_ack",
                            "job_id": msg.job_id,
                            "detail": "Resume requested",
                        }
                    )
                case WsSubscribe():
                    logger.info("Subscribe request for %d job(s)", len(msg.job_ids))
                    await websocket.send_json(
                        {
                            "type": "subscribe_ack",
                            "job_ids": msg.job_ids,
                            "detail": f"Subscribed to {len(msg.job_ids)} job(s)",
                        }
                    )
                case _:
                    await websocket.send_json(
                        {"type": "error", "detail": "Unknown action"}
                    )
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception:
        logger.exception("WebSocket error")
    finally:
        broadcaster.connections.discard(websocket)
