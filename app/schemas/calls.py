from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

CallType = Literal["audio", "video"]


class CallCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    callee_id: UUID = Field(description="User id of the person being called")
    call_type: CallType = "video"


class CallOut(BaseModel):
    id: str
    room_id: str
    caller_id: str
    callee_id: str
    call_type: str
    status: str
    created_at: datetime | None = None
    answered_at: datetime | None = None
    ended_at: datetime | None = None


class CallSessionOut(BaseModel):
    """A call plus the caller's room token."""

    call: CallOut
    token: str
    expires_in: int
    notified_devices: int = Field(
        default=0, description="Device tokens the incoming-call push reached"
    )


class CallTokenOut(BaseModel):
    token: str
    room_id: str
    expires_in: int
