"""ZEGOCLOUD Server API v2 client.

Signature: md5(AppId + SignatureNonce + ServerSecret + Timestamp), lowercase hex.
Every parameter (common and business) goes in the query string; ZEGO answers a JSON
body with `Code=2 input params error` for actions like CloseRoom.
"""

import hashlib
import secrets
import time

import httpx

from app.core.config import settings
from app.services.zego_token import ZegoNotConfigured

SIGNATURE_VERSION = "2.0"
# The room is already gone, which is what the caller wanted.
ROOM_NOT_EXIST = 104


class ZegoApiError(RuntimeError):
    """ZEGO returned a non-zero Code, or the request could not be completed."""

    def __init__(self, message: str, code: int = -1):
        super().__init__(message)
        self.code = code


def generate_signature(app_id: int, signature_nonce: str, server_secret: str, timestamp: int) -> str:
    raw = f"{app_id}{signature_nonce}{server_secret}{timestamp}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _common_params() -> dict[str, str | int]:
    """Common parameters. A fresh nonce + timestamp is required for every request."""
    nonce = secrets.token_hex(8)
    timestamp = int(time.time())
    return {
        "AppId": settings.ZEGO_APP_ID,
        "SignatureNonce": nonce,
        "Timestamp": timestamp,
        "Signature": generate_signature(
            settings.ZEGO_APP_ID, nonce, settings.ZEGO_SERVER_SECRET, timestamp
        ),
        "SignatureVersion": SIGNATURE_VERSION,
    }


def call_action(action: str, params: dict | None = None) -> dict:
    """Call one Server API v2 action and return its `Data` object."""
    if not settings.zego_configured:
        raise ZegoNotConfigured(
            "ZEGO is not configured: set ZEGO_APP_ID and a 32-character ZEGO_SERVER_SECRET"
        )

    url = settings.ZEGO_API_BASE.rstrip("/") + "/"
    query = {"Action": action, **(params or {}), **_common_params()}
    try:
        response = httpx.get(url, params=query, timeout=settings.ZEGO_TIMEOUT_SECONDS)
        payload = response.json()
    except Exception as exc:
        raise ZegoApiError(f"ZEGO {action} request failed: {exc}") from exc

    code = payload.get("Code")
    if code != 0:
        request_id = payload.get("RequestId")
        detail = f"ZEGO {action} failed (Code={code}): {payload.get('Message', 'unknown error')}"
        if request_id:
            detail += f" [RequestId={request_id}]"
        raise ZegoApiError(detail, code if isinstance(code, int) else -1)
    return payload.get("Data") or {}


def close_room(room_id: str) -> dict:
    """Destroy a room and disconnect everyone in it. A room that is already gone is fine."""
    try:
        return call_action("CloseRoom", {"RoomId": room_id})
    except ZegoApiError as exc:
        if exc.code == ROOM_NOT_EXIST:
            return {}
        raise
