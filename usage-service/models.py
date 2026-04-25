"""Pydantic models for the usage service."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AccessTokenPayload(BaseModel):
    """Access JWT claims (same as identity + ai services)."""

    model_config = ConfigDict(extra="ignore")

    sub: str
    email: EmailStr
    tier: str = "free"
    token_type: str = "access"
    jti: str | None = None
    exp: int | None = None


class UsageLogIn(BaseModel):
    """Body for :http:`POST /usage/log`."""

    user_id: uuid.UUID
    route: str | None = Field(
        default=None, max_length=500, description="API path that consumed credits."
    )
    tokens: int = Field(
        default=0,
        ge=0,
        le=1_000_000_000,
        description="Estimated or billed tokens for this event.",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional free-form context (e.g. model name).",
    )


class DayStat(BaseModel):
    day: date
    requests: int
    tokens: int


class UsageStatsOut(BaseModel):
    user_id: str
    total_requests: int
    total_tokens: int
    by_day: list[DayStat] = Field(default_factory=list)


class TokensOut(BaseModel):
    user_id: str
    total_tokens: int
    by_day: list[DayStat] = Field(default_factory=list)


class RemainingOut(BaseModel):
    user_id: str
    tier: Literal["free", "pro"]
    daily_limit: int
    used_today: int
    remaining: int
    resets_at_utc: datetime = Field(
        description="Start of the next UTC day when the counter resets (exclusive upper bound)."
    )


class LogOut(BaseModel):
    ok: bool
    id: str
