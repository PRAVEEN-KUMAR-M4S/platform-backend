from datetime import datetime, timezone

from supabase import Client

from app.schemas.notifications import DeviceTokenRegister

TABLE = "device_tokens"


class DeviceTokenNotFound(Exception):
    """No row for this (user, token) pair. Deliberately indistinguishable from
    "belongs to someone else" so ownership cannot be probed."""


class DeviceTokenError(Exception):
    """The database rejected the operation."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _first_row(response) -> dict:
    rows = getattr(response, "data", None) or []
    if not rows:
        raise DeviceTokenError("Supabase returned no rows")
    return rows[0]


def register_device_token(client: Client, user_id: str, data: DeviceTokenRegister) -> dict:
    """Insert the token, or update it in place if it is already known.

    `token` is unique across the whole table, so when the same device signs in as a
    different user the row is reassigned to the caller. That is intentional: whoever
    currently holds the device (and therefore the FCM token) is the one who should
    receive its pushes, and the previous owner loses access instead of staying bound
    to a device they no longer control. The caller's id always wins here because it
    comes from the verified access token, never from the request body.
    """
    row = {
        "user_id": user_id,
        "token": data.token,
        "platform": data.platform,
        "device_id": data.device_id,
        "app_version": data.app_version,
        "last_seen_at": _now(),
    }
    response = client.table(TABLE).upsert(row, on_conflict="token").execute()
    return _first_row(response)


def list_device_tokens(client: Client, user_id: str, limit: int = 100) -> list[dict]:
    """The caller's own tokens. Scoped by `user_id`, never by a client input."""
    response = (
        client.table(TABLE)
        .select("id, token, platform, device_id")
        .eq("user_id", user_id)
        .limit(limit)
        .execute()
    )
    return getattr(response, "data", None) or []


def refresh_device_token(client: Client, user_id: str, token: str) -> dict:
    """Bump `last_seen_at` for the caller's own token."""
    response = (
        client.table(TABLE)
        .update({"last_seen_at": _now()})
        .eq("user_id", user_id)
        .eq("token", token)
        .execute()
    )
    rows = getattr(response, "data", None) or []
    if not rows:
        raise DeviceTokenNotFound(token)
    return rows[0]


def remove_device_token(client: Client, user_id: str, token: str) -> None:
    """Delete the caller's own token. Another user's token is simply not found."""
    response = (
        client.table(TABLE)
        .delete()
        .eq("user_id", user_id)
        .eq("token", token)
        .execute()
    )
    if not (getattr(response, "data", None) or []):
        raise DeviceTokenNotFound(token)
