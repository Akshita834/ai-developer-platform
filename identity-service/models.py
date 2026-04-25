"""Pydantic v2 request and response models for the identity service."""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator

# --- Domain enums ---


class Tier(StrEnum):
    """Subscription tier; drives daily request limits in the usage service."""

    FREE = "free"
    PRO = "pro"


# --- Auth ---


class UserRegisterRequest(BaseModel):
    """Request body for :http:`POST /auth/register`."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    tier: Tier = Tier.FREE

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            msg = "Password must include both letters and numbers"
            raise ValueError(msg)
        return v


class UserLoginRequest(BaseModel):
    """Request body for :http:`POST /auth/login`."""

    email: EmailStr
    password: str


class TokenRefreshRequest(BaseModel):
    """Request body for :http:`POST /auth/refresh`."""

    refresh_token: str = Field(min_length=10, description="Issued refresh JWT")


class UserPublic(BaseModel):
    """User fields returned to the client (no secrets)."""

    id: uuid.UUID
    email: EmailStr
    tier: Tier

    model_config = {"from_attributes": True}


class TokenPairResponse(BaseModel):
    """Access and refresh token pair with optional embedded user on register/login."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")
    user: UserPublic | None = None


class MeResponse(BaseModel):
    """Response for :http:`GET /auth/me`."""

    user: UserPublic


# --- API keys ---


class ApiKeyCreateRequest(BaseModel):
    """Request body for :http:`POST /api-keys/generate`."""

    name: str | None = Field(default=None, max_length=128, description="Optional label")


class ApiKeyOut(BaseModel):
    """A stored API key description (secret is never returned after creation)."""

    id: uuid.UUID
    key_prefix: str
    name: str | None
    created_at: str


class ApiKeyCreatedResponse(BaseModel):
    """Response when a new key is created; includes the raw secret once."""

    id: uuid.UUID
    key: str = Field(
        description="Full secret key; this value is only shown once. Store it securely."
    )
    key_prefix: str
    name: str | None
    created_at: str


class ApiKeyListResponse(BaseModel):
    """List of API key metadata for the current user."""

    items: list[ApiKeyOut]


class MessageResponse(BaseModel):
    """Generic success message payload."""

    message: str
    detail: str | None = None


# --- Internals (typed for repository rows) ---


class TokenPayload(BaseModel):
    """Verified JWT content used by protected routes."""

    sub: str
    email: EmailStr
    tier: Tier
    token_type: str  # "access" | "refresh"
    jti: str | None = None
    exp: int | None = None
    raw: dict[str, Any] = Field(default_factory=dict, exclude=True)
