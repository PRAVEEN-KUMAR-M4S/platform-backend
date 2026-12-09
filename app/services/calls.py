"""Call sessions.

Every query is scoped by the authenticated user: a participant lookup filters on
`caller_id`/`callee_id`, and state transitions additionally pin the column that makes
the transition legal (e.g. accept also filters `callee_id` + `status='ringing'`).
"""

import logging
from datetime import datetime, timezone
from uuid import uuid4

from supabase import Client

from app.services.device_tokens import list_device_tokens
from app.services.push import PushNotConfigured, send_data_push, send_push

TABLE = "calls"

logger = logging.getLogger(__name__)


class CallNotFound(Exception):
    """No such call, or the caller is not a participant (deliberately the same)."""


class CallTargetNotFound(Exception):
    """The callee user does not exist."""


class CallForbidden(Exception):
    """Participant wants to perform an action reserved for the other party."""


class CallStateError(Exception):
    """The call is not in a state that allows this transition."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def participant_filter(user_id: str) -> str:
    return f"caller_id.eq.{user_id},callee_id.eq.{user_id}"


def ensure_user_exists(client: Client, user_id: str) -> None:
    response = client.table("users").select("id").eq("id", user_id).limit(1).execute()
    if not (getattr(response, "data", None) or []):
        raise CallTargetNotFound(user_id)


def new_room_id() -> str:
    """A room id that is unique per call and never chosen by the client."""
    return f"call_{uuid4().hex}"


def create_call(
    client: Client, caller_id: str, callee_id: str, call_type: str, room_id: str
) -> dict:
    response = (
        client.table(TABLE)
        .insert(
            {
                "room_id": room_id,
                "caller_id": caller_id,
                "callee_id": callee_id,
                "call_type": call_type,
                "status": "ringing",
            }
        )
        .execute()
    )
    rows = getattr(response, "data", None) or []
    if not rows:
        raise RuntimeError("Supabase returned no row for the new call")
    return rows[0]


def get_participant_call(client: Client, user_id: str, call_id: str) -> dict:
    response = (
        client.table(TABLE)
        .select("*")
        .eq("id", call_id)
        .or_(participant_filter(user_id))
        .execute()
    )
    rows = getattr(response, "data", None) or []
    if not rows:
        raise CallNotFound(call_id)
    return rows[0]


def list_calls(client: Client, user_id: str, limit: int = 20, offset: int = 0) -> list[dict]:
    response = (
        client.table(TABLE)
        .select("*")
        .or_(participant_filter(user_id))
        .order("created_at", desc=True)
        .limit(limit)
        .offset(offset)
        .execute()
    )
    return getattr(response, "data", None) or []


def _callee_transition(
    client: Client, user_id: str, call_id: str, status: str, timestamp_field: str, action: str
) -> dict:
    """Move a ringing call to `status`; only its callee may do so."""
    call = get_participant_call(client, user_id, call_id)
    if call["callee_id"] != user_id:
        raise CallForbidden(f"Only the callee can {action} this call")
    if call["status"] != "ringing":
        raise CallStateError(f"Call is already {call['status']}")

    # The status filter keeps a double-accept race harmless: the loser matches no row.
    response = (
        client.table(TABLE)
        .update({"status": status, timestamp_field: _now()})
        .eq("id", call_id)
        .eq("callee_id", user_id)
        .eq("status", "ringing")
        .execute()
    )
    rows = getattr(response, "data", None) or []
    if not rows:
        raise CallStateError("Call is no longer ringing")
    return rows[0]


def accept_call(client: Client, user_id: str, call_id: str) -> dict:
    return _callee_transition(client, user_id, call_id, "accepted", "answered_at", "accept")


def decline_call(client: Client, user_id: str, call_id: str) -> dict:
    return _callee_transition(client, user_id, call_id, "declined", "ended_at", "decline")


def end_call(client: Client, user_id: str, call_id: str) -> dict:
    """End the call from either side. Already-finished calls are returned unchanged."""
    call = get_participant_call(client, user_id, call_id)
    if call["status"] in ("declined", "ended"):
        return call

    response = (
        client.table(TABLE)
        .update({"status": "ended", "ended_at": _now()})
        .eq("id", call_id)
        .or_(participant_filter(user_id))
        .execute()
    )
    rows = getattr(response, "data", None) or []
    if not rows:
        raise CallStateError("Call could not be ended")
    return rows[0]


def ring_callee(client: Client, call: dict, caller_name: str) -> int:
    """Push an incoming-call notification to every device the callee registered.

    Never raises on a delivery problem: the call row exists either way and the client
    polls `GET /calls/{id}` as a fallback. Returns how many devices were reached.
    """
    callee_id = str(call["callee_id"])
    try:
        tokens = list_device_tokens(client, callee_id)
    except Exception as exc:
        logger.warning(
            "Could not load device tokens for callee %s (call %s): %s",
            callee_id,
            call["id"],
            exc,
        )
        return 0

    if not tokens:
        # The usual cause: the callee never registered an FCM token (its
        # POST /api/v1/notifications/devices failed or never ran).
        logger.warning(
            "No device tokens for callee %s, so call %s was not pushed",
            callee_id,
            call["id"],
        )
        return 0

    # Data-only on purpose: a `notification` block makes Android draw the push
    # itself while the app is backgrounded or killed, and the app then never runs
    # its FCM service, so the native call screen cannot open. These keys are what
    # that service reads to build the ringing session.
    payload = {
        "type": "incoming_call",
        "call_id": str(call["id"]),
        "room_id": call["room_id"],
        "call_type": call["call_type"],
        "caller_id": str(call["caller_id"]),
        "caller_name": caller_name,
    }
    delivered = 0
    for row in tokens:
        try:
            send_data_push(row["token"], payload)
            delivered += 1
        except PushNotConfigured as exc:
            logger.warning("Push is not configured, cannot ring callee: %s", exc)
            return delivered
        except Exception as exc:
            logger.warning(
                "Push to one device of callee %s failed (call %s): %s",
                callee_id,
                call["id"],
                exc,
            )
            continue
    return delivered
