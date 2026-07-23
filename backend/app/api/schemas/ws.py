"""Pydantic models for WebSocket messages (client → server and server → client)."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

# ── Client → Server ──


class WsCancel(BaseModel):
    action: Literal["cancel"] = "cancel"
    job_id: str


class WsPause(BaseModel):
    action: Literal["pause"] = "pause"
    job_id: str


class WsResume(BaseModel):
    action: Literal["resume"] = "resume"
    job_id: str


class WsSubscribe(BaseModel):
    action: Literal["subscribe"] = "subscribe"
    job_ids: list[str]


WsClientMessage = Annotated[
    WsCancel | WsPause | WsResume | WsSubscribe,
    Field(discriminator="action"),
]


# ── Server → Client ──


class WsProgress(BaseModel):
    type: Literal["progress"] = "progress"
    job_id: str
    trade_date: str
    file_key: str
    status: str
    rows_inserted: int = 0


class WsStatusChange(BaseModel):
    type: Literal["status_change"] = "status_change"
    job_id: str
    trade_date: str
    status: str
    error: str | None = None


WsServerMessage = Annotated[
    WsProgress | WsStatusChange,
    Field(discriminator="type"),
]
