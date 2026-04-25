"""
Decode access tokens issued by the identity service (``python-jose``).
"""

from __future__ import annotations

from typing import Any, cast

from jose import JWTError, jwt as jose_jwt

from exceptions import UnauthorizedError
from models import AccessTokenPayload

ACCESS = "access"


def decode_access_token(
    token: str, *, secret: str, algorithm: str
) -> AccessTokenPayload:
    try:
        raw: dict[str, Any] = cast(
            "dict[str, Any]",
            jose_jwt.decode(token, secret, algorithms=[algorithm]),
        )
    except JWTError as e:
        raise UnauthorizedError("Invalid access token") from e
    if raw.get("token_type") != ACCESS:
        raise UnauthorizedError("Not an access token")
    return AccessTokenPayload.model_validate(raw)


__all__ = ["decode_access_token", "ACCESS"]
