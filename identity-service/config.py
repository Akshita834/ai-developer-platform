"""Application configuration loaded from the environment.

All non-secret settings use explicit defaults; secrets must be provided via
environment variables in production.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service configuration."""

    model_config = SettingsConfigDict(
        env_file=(".env",),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_url: str = Field(
        ...,
        validation_alias="POSTGRES_URL",
        description="Async PostgreSQL connection string.",
    )
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias="REDIS_URL",
    )
    jwt_secret: str = Field(..., min_length=16, validation_alias="JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", validation_alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(
        default=30, ge=1, validation_alias="ACCESS_TOKEN_EXPIRE_MINUTES"
    )
    refresh_token_expire_days: int = Field(
        default=7, ge=1, validation_alias="REFRESH_TOKEN_EXPIRE_DAYS"
    )
    app_name: str = Field(
        default="identity-service", validation_alias="APP_NAME", description="Service name in logs"
    )
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    @field_validator("postgres_url", mode="before")
    @classmethod
    def _normalize_postgres_url(cls, v: Any) -> Any:
        """Accept asyncpg-style URLs from docker-compose (postgresql://)."""
        if isinstance(v, str) and v.startswith("postgresql+asyncpg://"):
            return "postgresql://" + v.split("postgresql+asyncpg://", 1)[1]
        return v

    @property
    def asyncpg_dsn(self) -> str:
        """DSN for asyncpg (postgresql://...)."""
        if isinstance(self.postgres_url, str):
            return self.postgres_url
        s = str(self.postgres_url)
        return s


@lru_cache
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance (singleton for the process)."""
    return Settings()  # type: ignore[call-arg]

