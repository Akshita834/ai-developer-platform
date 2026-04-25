"""Auth: Bearer JWT, path ``user_id`` must match token ``sub``."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, Path
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from config import get_settings
from exceptions import ForbiddenError, UnauthorizedError
from models import AccessTokenPayload
from services.jwt_decode import decode_access_token

bearer = HTTPBearer(auto_error=False)


async def get_token_payload(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AccessTokenPayload:
    if creds is None or not creds.credentials:
        raise UnauthorizedError("Not authenticated")
    s = get_settings()
    try:
        return decode_access_token(
            creds.credentials, secret=s.jwt_secret, algorithm=s.jwt_algorithm
        )
    except JWTError as e:
        raise UnauthorizedError("Invalid or expired access token") from e
    except UnauthorizedError:
        raise


CurrentUser = Annotated[AccessTokenPayload, Depends(get_token_payload)]


async def path_user_must_match_token(
    user_id: uuid.UUID = Path(..., description="User id (must match JWT `sub`)"),
    payload: AccessTokenPayload = Depends(get_token_payload),
) -> uuid.UUID:
    if str(user_id) != payload.sub:
        raise ForbiddenError("You may only access your own usage data")
    return user_id


PathUserId = Annotated[uuid.UUID, Depends(path_user_must_match_token)]


__all__ = [
    "CurrentUser",
    "PathUserId",
    "get_token_payload",
    "path_user_must_match_token",
]
