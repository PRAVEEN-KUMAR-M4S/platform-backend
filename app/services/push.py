import os

import firebase_admin
from firebase_admin import credentials, messaging

from app.core.config import settings


class PushNotConfigured(RuntimeError):
    """Raised when Firebase credentials are missing."""


def _ensure_firebase_app() -> None:
    if firebase_admin._apps:  # already initialised
        return

    credential_file = settings.FIREBASE_CREDENTIALS_FILE
    if credential_file and os.path.isfile(credential_file):
        cred = credentials.Certificate(credential_file)
    elif os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
        cred = credentials.ApplicationDefault()
    else:
        raise PushNotConfigured(
            "Firebase is not configured: set FIREBASE_CREDENTIALS_FILE to a service "
            "account JSON, or GOOGLE_APPLICATION_CREDENTIALS"
        )

    options = {"projectId": settings.FIREBASE_PROJECT_ID} if settings.FIREBASE_PROJECT_ID else None
    firebase_admin.initialize_app(cred, options)


def send_push(
    token: str,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
) -> str:
    """Send one notification to a single FCM token and return the FCM message id."""
    _ensure_firebase_app()

    message = messaging.Message(
        token=token,
        notification=messaging.Notification(title=title, body=body),
        data=data or {},
        android=messaging.AndroidConfig(priority="high"),
        apns=messaging.APNSConfig(
            headers={"apns-priority": "10"},
            payload=messaging.APNSPayload(
                aps=messaging.Aps(sound="default", content_available=True)
            ),
        ),
    )
    return messaging.send(message)


def send_data_push(
    token: str,
    data: dict[str, str],
    ttl_seconds: int = 60,
) -> str:
    """Send one data-only, high-priority message and return the FCM message id.

    This is the call path. No `notification` block is sent on purpose: with one,
    Android builds the notification itself and never wakes the app, so the native
    call screen cannot appear. A data-only message runs the app's own FCM service
    even when the app is backgrounded or killed, and it can then ring and show the
    full-screen call UI. High priority is required as well: Android 12+ only lets
    such a process start a call foreground service at high priority.

    `ttl_seconds` keeps an undelivered call push from ringing long after the call
    ended: FCM drops it when the device stays offline past that point.
    """
    if not data:
        raise ValueError("A data-only push needs at least one key")

    _ensure_firebase_app()

    message = messaging.Message(
        token=token,
        data={key: str(value) for key, value in data.items()},
        android=messaging.AndroidConfig(
            priority="high",
            ttl=ttl_seconds,
            direct_boot_ok=False,
        ),
        apns=messaging.APNSConfig(
            headers={"apns-priority": "10"},
            payload=messaging.APNSPayload(aps=messaging.Aps(content_available=True)),
        ),
    )
    return messaging.send(message)
