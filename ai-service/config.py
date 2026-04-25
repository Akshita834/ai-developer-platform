"""
Environment-driven configuration for the AI service.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All runtime settings. Defaults are suitable for local development with
    ``docker compose``; production must override secrets via the environment.
    """

    model_config = SettingsConfigDict(
        env_file=(".env",),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_url: str = Field(..., validation_alias="POSTGRES_URL")
    redis_url: str = Field(default="redis://localhost:6379/0", validation_alias="REDIS_URL")
    gemini_api_key: str = Field(..., min_length=1, validation_alias="GEMINI_API_KEY")
    jwt_secret: str = Field(..., min_length=16, validation_alias="JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", validation_alias="JWT_ALGORITHM")

    gemini_model: str = Field(
        default="gemini-1.5-flash", validation_alias="GEMINI_MODEL"
    )
    embedding_model: str = Field(
        default="all-MiniLM-L6-v2", validation_alias="EMBEDDING_MODEL"
    )
    embedding_dim: int = Field(default=384, ge=1, validation_alias="EMBEDDING_DIM")

    celery_broker_url: str = Field(
        default="redis://localhost:6379/1", validation_alias="CELERY_BROKER_URL"
    )
    celery_result_backend: str = Field(
        default="redis://localhost:6379/1", validation_alias="CELERY_RESULT_BACKEND"
    )

    app_name: str = Field(default="ai-service", validation_alias="APP_NAME")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    @field_validator("postgres_url", mode="before")
    @classmethod
    def _normalize_dsn(cls, v: Any) -> Any:
        if isinstance(v, str) and v.startswith("postgresql+asyncpg://"):
            return "postgresql://" + v.removeprefix("postgresql+asyncpg://")
        return v


@lru_cache
def get_settings() -> Settings:
    """Process-wide cached :class:`Settings` instance."""
    return Settings()  # type: ignore[call-arg]


__all__ = ["Settings", "get_settings"]
