"""Authentication routes: register, login, refresh, and current user profile."""

from __future__ import annotations

import logging
import uuid

import asyncpg
from fastapi import APIRouter, HTTPException, status
from jose import JWTError
from passlib.exc import InvalidHashError

from database import UserRow
from deps import CurrentUser, UserRepoDep
from exceptions import ConflictError, UnauthorizedError
from models import (
    MeResponse,
    Tier,
    TokenPairResponse,
    TokenPayload,
    TokenRefreshRequest,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)
from services.jwt_service import REFRESH_TYPE, create_tokens, decode_and_validate
from services.password_service import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _row_to_public(row: UserRow) -> UserPublic:
    return UserPublic(
        id=row.id,
        email=row.email,  # type: ignore[arg-type]
        tier=Tier(str(row.tier)),
    )


@router.post(
    "/register",
    response_model=TokenPairResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user and return JWT tokens",
)
async def register(
    body: UserRegisterRequest,
    repo: UserRepoDep,
) -> TokenPairResponse:
    """
    Hash the password, create a user row, and return access/refresh tokens.

    When the email is already in use, responds with 409.
    """
    if await repo.get_user_by_email(str(body.email)) is not None:
        raise ConflictError("Email is already registered")
    pw_hash = hash_password(body.password)
    try:
        row = await repo.create_user(
            str(body.email),
            pw_hash,
            body.tier,
        )
    except asyncpg.exceptions.UniqueViolationError as e:  # noqa: BLE001
        logger.info("Register race on email: %s", e)
        raise ConflictError("Email is already registered") from e
    except ValueError as e:
        # In-memory test store signals duplicates with ValueError
        if "email" in str(e).lower() or "taken" in str(e).lower():
            raise ConflictError("Email is already registered") from e
        raise
    except Exception:  # noqa: BLE001
        logger.exception("User creation failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create user",
        ) from None
    tokens = create_tokens(
        user_id=row.id,
        email=row.email,
        tier=Tier(str(row.tier)),
    )
    return TokenPairResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type="bearer",
        expires_in=tokens.access_expires_seconds,
        user=_row_to_public(row),
    )


@router.post(
    "/login",
    response_model=TokenPairResponse,
    summary="Log in and receive JWTs",
)
async def login(
    body: UserLoginRequest,
    repo: UserRepoDep,
) -> TokenPairResponse:
    """
    Verify credentials; on success return access/refresh token pair; else 401.
    """
    row = await repo.get_user_by_email(str(body.email))
    if row is None:
        raise UnauthorizedError("Invalid email or password")
    try:
        ok = verify_password(body.password, row.password_hash)
    except InvalidHashError as e:
        logger.warning("Stored password hash invalid: %s", e)
        raise UnauthorizedError("Invalid email or password") from e
    if not ok:
        raise UnauthorizedError("Invalid email or password")
    tokens = create_tokens(
        user_id=row.id,
        email=row.email,
        tier=Tier(str(row.tier)),
    )
    return TokenPairResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type="bearer",
        expires_in=tokens.access_expires_seconds,
    )


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
    summary="Obtain a new access token (and new refresh) using a refresh token",
)
async def refresh(
    body: TokenRefreshRequest,
    repo: UserRepoDep,
) -> TokenPairResponse:
    """
    Exchange a **refresh** JWT for a new access/refresh token pair.
    """
    try:
        payload = decode_and_validate(
            body.refresh_token,
            expect_type=REFRESH_TYPE,
        )
    except JWTError as e:
        raise UnauthorizedError("Invalid or expired refresh token") from e
    try:
        uid = uuid.UUID(payload.sub)
    except ValueError as e:
        raise UnauthorizedError("Invalid user id in token") from e
    row = await repo.get_user_by_id(uid)
    if row is None:
        raise UnauthorizedError("User not found for refresh")
    if Tier(str(row.tier)) != payload.tier or row.email != str(payload.email):
        logger.info("User changed since token issued: %s", uid)
    tokens = create_tokens(
        user_id=row.id,
        email=row.email,
        tier=Tier(str(row.tier)),
    )
    return TokenPairResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type="bearer",
        expires_in=tokens.access_expires_seconds,
    )


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get current user (from access token, reconciled with database)",
)
async def me(
    claims: CurrentUser,
    repo: UserRepoDep,
) -> MeResponse:
    """
    Return the current user, loading the latest row from the database so tier
    and email match persisted state.
    """
    try:
        uid = uuid.UUID(claims.sub)
    except ValueError as e:
        raise UnauthorizedError("Invalid user id in token") from e
    row = await repo.get_user_by_id(uid)
    if row is None:
        raise UnauthorizedError("User not found")
    return MeResponse(user=_row_to_public(row))

