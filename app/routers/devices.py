from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.core.security import CurrentUser, get_current_user
from app.db.supabase_client import SupabaseNotConfigured, get_supabase_admin
from app.schemas.notifications import (
    DeviceTokenOut,
    DeviceTokenRegister,
    PushContent,
    PushResult,
    PushToDevicesResponse,
)
from app.services.device_tokens import (
    DeviceTokenNotFound,
    list_device_tokens,
    refresh_device_token,
    register_device_token,
    remove_device_token,
)
from app.services.push import PushNotConfigured, send_push

router = APIRouter(prefix="/notifications/devices", tags=["devices"])

DeviceTokenPath = Annotated[str, Path(min_length=10, max_length=4096)]


def _admin():
    try:
        return get_supabase_admin()
    except SupabaseNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@contextmanager
def _db_errors(action: str):
    """Translate service-layer failures into HTTP responses.

    A token that is missing (or owned by someone else) is always a 404; anything else
    is a failed upstream call. `DeviceTokenNotFound` is a subclass of `Exception`, so it
    must stay ahead of the generic clause.
    """
    try:
        yield
    except DeviceTokenNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Device token not found"
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not {action}: {exc}",
        ) from exc


@router.post("", response_model=DeviceTokenOut)
async def register_device(
    payload: DeviceTokenRegister,
    current_user: CurrentUser = Depends(get_current_user),
) -> DeviceTokenOut:
    """Register the caller's FCM token (safe to call on every app start).

    The row's owner is the authenticated user; re-registering an existing token
    refreshes its metadata instead of creating a duplicate.
    """
    with _db_errors("save device token"):
        row = register_device_token(_admin(), current_user.id, payload)
    return DeviceTokenOut(**row)


@router.patch("/{token}", response_model=DeviceTokenOut)
async def refresh_device(
    token: DeviceTokenPath,
    current_user: CurrentUser = Depends(get_current_user),
) -> DeviceTokenOut:
    """Mark the caller's token as still in use (updates `last_seen_at`)."""
    with _db_errors("refresh device token"):
        row = refresh_device_token(_admin(), current_user.id, token)
    return DeviceTokenOut(**row)


@router.delete("/{token}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    token: DeviceTokenPath,
    current_user: CurrentUser = Depends(get_current_user),
) -> None:
    """Remove the caller's token (call this on logout)."""
    with _db_errors("remove device token"):
        remove_device_token(_admin(), current_user.id, token)


@router.post("/push", response_model=PushToDevicesResponse)
async def push_to_my_devices(
    payload: PushContent,
    current_user: CurrentUser = Depends(get_current_user),
) -> PushToDevicesResponse:
    """Send a notification to every token registered to the caller.

    Each device is attempted independently: one stale token fails on its own instead
    of aborting the whole call, so the response shows what was actually delivered.
    """
    tokens = list_device_tokens(_admin(), current_user.id)

    results: list[PushResult] = []
    for row in tokens:
        try:
            message_id = send_push(
                row["token"], payload.title, payload.body, payload.data
            )
            results.append(
                PushResult(device_token_id=row["id"], success=True, message_id=message_id)
            )
        except PushNotConfigured as exc:
            # Configuration problem, not a per-device failure: stop and say so.
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
            ) from exc
        except Exception as exc:
            results.append(
                PushResult(device_token_id=row["id"], success=False, error=str(exc))
            )

    sent = sum(1 for result in results if result.success)
    return PushToDevicesResponse(sent=sent, failed=len(results) - sent, results=results)
