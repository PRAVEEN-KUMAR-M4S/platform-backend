"""User accounts, stored in the `users` table with scrypt password hashes."""

from datetime import datetime, timezone

from supabase import Client

from app.core.passwords import hash_password

TABLE = "users"
AUTH_COLUMNS = "id, email, full_name, created_at, password_hash"
PUBLIC_COLUMNS = "id, email, full_name, created_at"


class UserExists(Exception):
    """An account already uses this email address."""


class UserNotFound(Exception):
    """No account with this id."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _rows(response) -> list[dict]:
    return getattr(response, "data", None) or []


def create_user(client: Client, email: str, password: str, full_name: str | None) -> dict:
    """Insert an account and return it (including `password_hash`, for token claims)."""
    row = {
        "email": email.lower(),
        "password_hash": hash_password(password),
        "full_name": full_name,
    }
    try:
        response = client.table(TABLE).insert(row).execute()
    except Exception as exc:
        # 23505 = unique violation on email; the pre-check in the router is not
        # enough on its own because two signups can race.
        text = str(exc)
        if "23505" in text or "duplicate key" in text.lower():
            raise UserExists(email) from exc
        raise
    rows = _rows(response)
    if not rows:
        raise RuntimeError("Database returned no row for the new user")
    return rows[0]


def get_user_by_email(client: Client, email: str) -> dict | None:
    rows = _rows(
        client.table(TABLE)
        .select(AUTH_COLUMNS)
        .eq("email", email.lower())
        .limit(1)
        .execute()
    )
    return rows[0] if rows else None


def get_user(client: Client, user_id: str) -> dict | None:
    rows = _rows(
        client.table(TABLE).select(PUBLIC_COLUMNS).eq("id", user_id).limit(1).execute()
    )
    return rows[0] if rows else None


def update_password(client: Client, user_id: str, new_password: str) -> None:
    rows = _rows(
        client.table(TABLE)
        .update({"password_hash": hash_password(new_password), "updated_at": _now()})
        .eq("id", user_id)
        .execute()
    )
    if not rows:
        raise UserNotFound(user_id)
