from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables / .env file."""

    APP_NAME: str = "Audio video"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    # Comma-separated list of allowed browser origins (no wildcards).
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    # Database: Supabase Postgres over PostgREST. The service-role key is server-side
    # only and is the only key this app needs now that auth is our own.
    SUPABASE_URL: str = "https://movkdrcvglduwlwbfuqb.supabase.co"
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    # Our own auth. JWT_SECRET is required: no default, so a missing secret fails
    # loudly at startup instead of signing tokens with a guessable key.
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_TTL_MINUTES: int = 60
    REFRESH_TOKEN_TTL_DAYS: int = 30

    # Firebase (server-side push). Either a service account JSON file
    # (FIREBASE_CREDENTIALS_FILE) or GOOGLE_APPLICATION_CREDENTIALS.
    FIREBASE_CREDENTIALS_FILE: str = ""
    FIREBASE_PROJECT_ID: str = ""

    # ZEGOCLOUD. ZEGO_APP_ID / ZEGO_SERVER_SECRET come from Console -> Project Management.
    ZEGO_APP_ID: int = 0
    ZEGO_SERVER_SECRET: str = ""
    ZEGO_API_BASE: str = "https://rtc-api.zego.im"
    ZEGO_TOKEN_TTL_SECONDS: int = 3600
    ZEGO_TIMEOUT_SECONDS: float = 10.0

    # Push test routes are for local testing only.
    ENABLE_TEST_PUSH_ROUTES: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("ZEGO_APP_ID", mode="before")
    @classmethod
    def _blank_int_is_unset(cls, value):
        # `ZEGO_APP_ID=` in .env (the shipped default) must not crash startup.
        if value is None or (isinstance(value, str) and not value.strip()):
            return 0
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def zego_configured(self) -> bool:
        # ZEGO requires a 32-character server secret for token AES-256 encryption.
        return bool(self.ZEGO_APP_ID and len(self.ZEGO_SERVER_SECRET) == 32)


settings = Settings()
