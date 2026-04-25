"""Environment-backed settings for the usage service."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env",),
        extra="ignore",
    )

    postgres_url: str = Field(..., validation_alias="POSTGRES_URL")
    redis_url: str = Field(..., validation_alias="REDIS_URL")
    jwt_secret: str = Field(..., min_length=16, validation_alias="JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", validation_alias="JWT_ALGORITHM")
    app_name: str = Field(default="usage-service", validation_alias="APP_NAME")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    free_daily_request_limit: int = Field(
        default=10, ge=1, validation_alias="FREE_DAILY_REQUEST_LIMIT"
    )
    pro_daily_request_limit: int = Field(
        default=100, ge=1, validation_alias="PRO_DAILY_REQUEST_LIMIT"
    )

    @field_validator("postgres_url", mode="before")
    @classmethod
    def _norm(cls, v: Any) -> Any:
        if isinstance(v, str) and v.startswith("postgresql+asyncpg://"):
            return "postgresql://" + v.removeprefix("postgresql+asyncpg://")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


__all__ = ["Settings", "get_settings"]
