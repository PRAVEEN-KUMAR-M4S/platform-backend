from functools import lru_cache

from supabase import Client, create_client

from app.core.config import settings


class SupabaseNotConfigured(RuntimeError):
    """Raised when the database credentials are missing from the environment."""


@lru_cache
def get_supabase_admin() -> Client:
    """Database client. The service-role key bypasses RLS, so it stays server-side."""
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise SupabaseNotConfigured(
            "Database is not configured: set SUPABASE_URL and "
            "SUPABASE_SERVICE_ROLE_KEY in .env"
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
