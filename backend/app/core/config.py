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
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
