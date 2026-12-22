from functools import lru_cache

from pydantic import field_validator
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

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
