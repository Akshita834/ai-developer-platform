"""FastAPI dependencies: repository access and JWT-protected current user."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from database import UserRepository
from exceptions import ForbiddenError, UnauthorizedError
from models import TokenPayload, UserPublic, Tier
from services.jwt_service import ACCESS_TYPE, decode_and_validate

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)


def get_user_repository(request: Request) -> UserRepository:
    """
    Return the :class:`UserRepository` bound on ``app.state`` during startup.

    This dependency is overriden in unit tests to use an in-memory store.
    """
    repo: UserRepository = request.app.state.user_repository
    return repo


UserRepoDep = Annotated[UserRepository, Depends(get_user_repository)]


async def get_token_payload(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> TokenPayload:
    """
    Decode a Bearer access token and return its verified payload.

    Raises:
        :class:`exceptions.UnauthorizedError` (→ HTTP 401): If the token is
        missing, invalid, or not an *access* token.
    """
    if creds is None or not creds.credentials:
        raise UnauthorizedError("Not authenticated")
    try:
        payload = decode_and_validate(creds.credentials, expect_type=ACCESS_TYPE)
    except JWTError as e:
        logger.debug("JWT validation failed: %s", e)
        raise UnauthorizedError("Invalid or expired access token") from e
    return payload


def require_tiers(*tiers: Tier) -> Callable[..., Awaitable[TokenPayload]]:
    """
    Return a FastAPI dependency that enforces the caller's token tier is one of
    ``tiers`` (in addition to valid JWT + access type).
    """

    wanted: set[str] = {t.value for t in tiers}

    async def _dep(payload: TokenPayload = Depends(get_token_payload)) -> TokenPayload:
        if payload.tier.value not in wanted:
            msg = f"This action requires one of: {', '.join(sorted(wanted))}"
            raise ForbiddenError(msg)
        return payload

    return _dep


CurrentUser = Annotated[TokenPayload, Depends(get_token_payload)]


def token_payload_to_public(payload: TokenPayload) -> UserPublic:
    """Map a :class:`TokenPayload` to the API shape for ``user`` in responses."""
    return UserPublic(
        id=uuid.UUID(payload.sub),
        email=payload.email,
        tier=payload.tier,
    )
