from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.core.security import CurrentUser, get_current_user
from app.db.supabase_client import SupabaseNotConfigured, get_supabase_admin
from app.schemas.calls import (
    CallCreateRequest,
    CallOut,
    CallSessionOut,
    CallTokenOut,
)
from app.services import calls as calls_service
from app.services.calls import (
    CallForbidden,
    CallNotFound,
    CallStateError,
    CallTargetNotFound,
)
from app.services.zego_api import ZegoApiError, close_room
from app.services.zego_token import ZegoNotConfigured, generate_room_token

router = APIRouter(prefix="/calls", tags=["calls"])

CallIdPath = Annotated[str, Path(min_length=1, max_length=64)]


def _admin():
    try:
        return get_supabase_admin()
    except SupabaseNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@contextmanager
def _call_errors(action: str):
    """Map service-layer failures onto HTTP responses."""
    try:
        yield
    except CallNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Call not found"
        ) from exc
    except CallTargetNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Callee not found"
        ) from exc
    except CallForbidden as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except CallStateError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except ZegoNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except Exception as exc:  # includes ZegoApiError
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not {action}: {exc}",
        ) from exc


def _display_name(user: CurrentUser) -> str:
    return user.full_name or user.email or "Someone"


@router.post("", response_model=CallSessionOut, status_code=status.HTTP_201_CREATED)
async def create_call(
    payload: CallCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> CallSessionOut:
    """Start a call: create the session, ring the callee, return the caller's token."""
    callee_id = str(payload.callee_id)
    if callee_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot call yourself"
        )

    client = _admin()
    with _call_errors("create call"):
        calls_service.ensure_user_exists(client, callee_id)
        room_id = calls_service.new_room_id()
        # Mint the token before inserting: if ZEGO is not configured the call is
        # rejected here and no ringing row is left behind for the callee to see.
        token, ttl = generate_room_token(current_user.id, room_id)
        call = calls_service.create_call(
            client, current_user.id, callee_id, payload.call_type, room_id
        )

    notified = calls_service.ring_callee(client, call, _display_name(current_user))
    return CallSessionOut(
        call=CallOut(**call),
        token=token,
        expires_in=ttl,
        notified_devices=notified,
    )


@router.post("/{call_id}/accept", response_model=CallTokenOut)
async def accept_call(
    call_id: CallIdPath,
    current_user: CurrentUser = Depends(get_current_user),
) -> CallTokenOut:
    """Callee accepts; returns the token needed to join the room."""
    client = _admin()
    with _call_errors("accept call"):
        call = calls_service.accept_call(client, current_user.id, call_id)
        token, ttl = generate_room_token(current_user.id, call["room_id"])
    return CallTokenOut(token=token, room_id=call["room_id"], expires_in=ttl)


@router.post("/{call_id}/decline", response_model=CallOut)
async def decline_call(
    call_id: CallIdPath,
    current_user: CurrentUser = Depends(get_current_user),
) -> CallOut:
    """Callee declines the call."""
    with _call_errors("decline call"):
        call = calls_service.decline_call(_admin(), current_user.id, call_id)
    return CallOut(**call)


@router.post("/{call_id}/end", response_model=CallOut)
async def end_call(
    call_id: CallIdPath,
    current_user: CurrentUser = Depends(get_current_user),
) -> CallOut:
    """Either participant hangs up. Also destroys the ZEGO room (best effort)."""
    client = _admin()
    with _call_errors("end call"):
        call = calls_service.end_call(client, current_user.id, call_id)

    try:
        close_room(call["room_id"])
    except (ZegoNotConfigured, ZegoApiError):
        pass  # Room may already be gone, or ZEGO is not configured. The call is ended.
    return CallOut(**call)


@router.get("/{call_id}", response_model=CallOut)
async def get_call(
    call_id: CallIdPath,
    current_user: CurrentUser = Depends(get_current_user),
) -> CallOut:
    """Current state of a call (only participants can read it)."""
    with _call_errors("load call"):
        call = calls_service.get_participant_call(_admin(), current_user.id, call_id)
    return CallOut(**call)


@router.get("", response_model=list[CallOut])
async def list_calls(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    current_user: CurrentUser = Depends(get_current_user),
) -> list[CallOut]:
    """The caller's recent calls, newest first."""
    with _call_errors("load call history"):
        rows = calls_service.list_calls(_admin(), current_user.id, limit, offset)
    return [CallOut(**row) for row in rows]
