from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "HireHub API"
    environment: str = "development"

    # postgresql+psycopg://user:password@host:5432/dbname
    database_url: str = (
        "postgresql+psycopg://hirehub:hirehub@localhost:5432/hirehub"
    )

    # Change this in production. Generate one with:
    # python -c "import secrets; print(secrets.token_urlsafe(32))"
    secret_key: str = "dev-only-change-me-use-a-long-random-secret"
    access_token_expire_minutes: int = 30

    # Comma-separated list, e.g. "http://localhost:5173,https://your-app.vercel.app"
    cors_origins: str = "http://localhost:5173"

    # Public demo accounts (see app/services/seed_service.py). Enable only
    # on the portfolio demo deployment, never with real user data.
    seed_demo_data: bool = False

    # Auth rate limiting (see app/core/rate_limit.py): max attempts per
    # client IP inside a rolling window, counted separately per endpoint.
    # Defaults are generous so shared NAT/proxy IPs on the public demo do
    # not lock out normal users; set attempts to 0 to disable a limit.
    login_rate_limit_attempts: int = 20
    login_rate_limit_window_seconds: int = 300
    register_rate_limit_attempts: int = 20
    register_rate_limit_window_seconds: int = 3600
    # Per-user limits for the two write endpoints a candidate can spam:
    # applying to jobs and uploading a CV (see app/core/rate_limit.py).
    apply_rate_limit_attempts: int = 30
    apply_rate_limit_window_seconds: int = 3600
    cv_upload_rate_limit_attempts: int = 20
    cv_upload_rate_limit_window_seconds: int = 3600
    # Per-user chat message limit (REST + WebSocket share one bucket).
    chat_rate_limit_attempts: int = 60
    chat_rate_limit_window_seconds: int = 60

    # Optional bootstrap admin. When both are set, the app creates
    # that admin on startup if missing (see services/admin_service.py).
    # It never promotes an existing candidate/company account and
    # never resets an existing admin password. Use a strong, unique
    # password; there is no default admin credential in production.
    admin_email: str | None = None
    admin_password: str | None = None
    admin_full_name: str = "HireHub Admin"

    # Payments. The only built-in provider is "mock": a demo checkout
    # that never touches real money or card data. A real provider
    # (VNPay/MoMo/Stripe) plugs in behind the same payment_orders +
    # signed webhook contract; set PAYMENT_WEBHOOK_SECRET to enable
    # the webhook endpoint.
    payment_provider: str = "mock"
    payment_webhook_secret: str | None = None
    payment_order_ttl_minutes: int = 30

    @field_validator("admin_email", "admin_password", mode="before")
    @classmethod
    def empty_admin_env_is_unset(cls, value):
        # Docker Compose passes ${ADMIN_EMAIL:-} etc., i.e. empty
        # strings when unset; treat blank as not configured.
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip() if isinstance(value, str) else value

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        # Hosting providers (Render, Neon, Heroku...) hand out
        # postgres:// or postgresql:// URLs; SQLAlchemy needs the driver.
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value[len("postgres://") :]
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @model_validator(mode="after")
    def production_must_not_use_dev_secret(self) -> "Settings":
        # The dev default secret is public in this repo: anyone could
        # forge JWTs with it. Refuse to start in production with it
        # (or with a too-short secret) instead of failing silently.
        if self.environment.lower() == "production" and (
            self.secret_key == "dev-only-change-me-use-a-long-random-secret"
            or len(self.secret_key) < 32
        ):
            raise ValueError(
                "SECRET_KEY must be set to a random value of at least "
                "32 characters in production"
            )
        if self.access_token_expire_minutes <= 0:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be positive")
        if bool(self.admin_email) != bool(self.admin_password):
            raise ValueError(
                "ADMIN_EMAIL and ADMIN_PASSWORD must be set together"
            )
        if self.admin_password is not None and len(self.admin_password) < 12:
            raise ValueError("ADMIN_PASSWORD must be at least 12 characters")
        if self.admin_email is not None and (
            "@" not in self.admin_email or len(self.admin_email) > 255
        ):
            raise ValueError("ADMIN_EMAIL must be a valid email address")
        if not self.admin_full_name.strip() or len(self.admin_full_name) > 255:
            raise ValueError("ADMIN_FULL_NAME must be 1..255 characters")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
