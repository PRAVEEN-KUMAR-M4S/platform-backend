from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DevicePlatform = Literal["android", "ios", "web", "unknown"]


class DeviceTokenRegister(BaseModel):
    """Body for registering (or re-registering) a device token.

    `extra="forbid"` matters: the owner is always taken from the verified access
    token, so a client that tries to send its own `user_id` gets a 422 instead of
    having it silently ignored.
    """

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=10, max_length=4096, description="FCM registration token")
    platform: DevicePlatform = "unknown"
    device_id: str | None = Field(default=None, max_length=255)
    app_version: str | None = Field(default=None, max_length=50)


class DeviceTokenOut(BaseModel):
    id: str
    token: str
    platform: str
    device_id: str | None = None
    app_version: str | None = None
    created_at: datetime | None = None
    last_seen_at: datetime | None = None


class PushContent(BaseModel):
    """Notification content, without a target. Shared by the push endpoints."""

    title: str = Field(default="Test notification", max_length=200)
    body: str = Field(default="Push from the audio/video backend", max_length=1000)
    data: dict[str, str] | None = Field(
        default=None, description="Optional key/value payload, e.g. call id and type"
    )


class TestPushRequest(PushContent):
    token: str = Field(min_length=1, description="FCM device registration token")


class TestPushResponse(BaseModel):
    success: bool
    message_id: str | None = None
    message: str


class PushResult(BaseModel):
    device_token_id: str
    success: bool
    message_id: str | None = None
    error: str | None = None


class PushToDevicesResponse(BaseModel):
    sent: int
    failed: int
    results: list[PushResult]
