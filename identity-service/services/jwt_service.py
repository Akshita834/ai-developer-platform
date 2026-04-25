"""Creation and validation of access and refresh JWTs using ``python-jose``."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, cast

from jose import JWTError, jwt as jose_jwt

from config import Settings, get_settings
from models import TokenPayload, Tier

logger = logging.getLogger(__name__)

ACCESS_TYPE = "access"
REFRESH_TYPE = "refresh"


@dataclass(frozen=True, slots=True)
class TokenBundle:
    """Newly signed token strings."""

    access_token: str
    refresh_token: str
    access_expires_seconds: int


def _now_utc() -> datetime:
    return datetime.now(tz=timezone.utc)


def _require_claims(data: dict[str, Any], required: set[str]) -> None:
    missing = required - set(data.keys())
    if missing:
        msg = f"Token missing required claims: {missing}"
        raise JWTError(msg)


def create_tokens(
    *,
    user_id: uuid.UUID,
    email: str,
    tier: Tier,
    settings: Settings | None = None,
) -> TokenBundle:
    """Issue a short-lived access token and a longer-lived refresh token."""
    s = settings or get_settings()
    iat = _now_utc()
    access_minutes = s.access_token_expire_minutes
    refresh_days = s.refresh_token_expire_days
    access_exp = iat + timedelta(minutes=access_minutes)
    refresh_exp = iat + timedelta(days=refresh_days)
    jti = str(uuid.uuid4())

    access_claims: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "tier": tier.value,
        "token_type": ACCESS_TYPE,
        "jti": jti,
        "iat": int(iat.timestamp()),
        "exp": int(access_exp.timestamp()),
    }
    refresh_claims: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "tier": tier.value,
        "token_type": REFRESH_TYPE,
        "jti": jti,
        "iat": int(iat.timestamp()),
        "exp": int(refresh_exp.timestamp()),
    }
    key = s.jwt_secret
    access_token: str = cast(
        "str", jose_jwt.encode(access_claims, key, algorithm=s.jwt_algorithm)
    )
    refresh_token: str = cast(
        "str", jose_jwt.encode(refresh_claims, key, algorithm=s.jwt_algorithm)
    )
    return TokenBundle(
        access_token=access_token,
        refresh_token=refresh_token,
        access_expires_seconds=access_minutes * 60,
    )


def decode_and_validate(
    token: str,
    *,
    expect_type: str | None = None,
    settings: Settings | None = None,
) -> TokenPayload:
    """
    Verify signature and return a :class:`TokenPayload`.

    Raises:
        jose.JWTError: on invalid, expired, or wrong-type tokens.
    """
    s = settings or get_settings()
    data = cast(
        "dict[str, Any]",
        jose_jwt.decode(
            token,
            s.jwt_secret,
            algorithms=[s.jwt_algorithm],
        ),
    )
    _require_claims(
        data, {"sub", "exp", "email", "tier", "token_type", "iat", "jti"}
    )
    ttype = str(data["token_type"])
    if expect_type is not None and ttype != expect_type:
        msg = f"Invalid token type: expected {expect_type}"
        raise JWTError(msg)
    if ttype not in (ACCESS_TYPE, REFRESH_TYPE):
        msg = "Invalid token type"
        raise JWTError(msg)
    try:
        tier = Tier(str(data["tier"]))
    except (ValueError, KeyError) as e:
        msg = "Invalid tier in token"
        raise JWTError(msg) from e
    return TokenPayload(
        sub=str(data["sub"]),
        email=str(data["email"]),
        tier=tier,
        token_type=ttype,
        jti=str(data.get("jti", "")) or None,
        exp=int(data["exp"]) if "exp" in data else None,
        raw=data,
    )


__all__ = [
    "ACCESS_TYPE",
    "REFRESH_TYPE",
    "TokenBundle",
    "create_tokens",
    "decode_and_validate",
    "JWTError",
]
