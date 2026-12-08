from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import CurrentUser, get_current_user
from app.schemas.notifications import TestPushRequest, TestPushResponse
from app.services.push import PushNotConfigured, send_push

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("/test", response_model=TestPushResponse)
async def send_test_notification(
    payload: TestPushRequest,
    current_user: CurrentUser = Depends(get_current_user),
) -> TestPushResponse:
    """TEST ONLY: send one push notification to a device token.

    Requires a valid access token so the endpoint cannot be used as an open push
    relay. Disabled when ENABLE_TEST_PUSH_ROUTES=false.
    """
    try:
        message_id = send_push(
            token=payload.token,
            title=payload.title,
            body=payload.body,
            data=payload.data,
        )
    except PushNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to send push notification: {exc}",
        ) from exc

    return TestPushResponse(
        success=True,
        message_id=message_id,
        message=f"Notification sent to user {current_user.id}",
    )
