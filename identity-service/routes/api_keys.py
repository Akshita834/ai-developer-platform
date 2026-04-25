"""User API key management: generate, list, and revoke (soft delete)."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid

from fastapi import APIRouter, status

from database import ApiKeyRow
from deps import CurrentUser, UserRepoDep
from exceptions import NotFoundError, UnauthorizedError
from models import (
    ApiKeyCreateRequest,
    ApiKeyCreatedResponse,
    ApiKeyListResponse,
    ApiKeyOut,
)

router = APIRouter(prefix="/api-keys", tags=["api-keys"])
logger = logging.getLogger(__name__)


def _format_ts(dt) -> str:
    """Format a timezone-aware or naive DB timestamp as ISO-8601 text."""
    if dt is None:
        return ""
    s = dt.isoformat()
    if s.endswith("+00:00"):
        s = s.replace("+00:00", "Z")
    return s


def _row_to_out(row: ApiKeyRow) -> ApiKeyOut:
    return ApiKeyOut(
        id=row.id,
        key_prefix=row.key_prefix,
        name=row.name,
        created_at=_format_ts(row.created_at),
    )


def _generate_plain_key() -> str:
    """
    Return a new uuid-based key string. The first segment is a fixed prefix
    for operator recognition: ``ak_{uuid4}_{random}``.
    """
    u = uuid.uuid4().hex
    tail = secrets.token_urlsafe(18).replace("-", "_")[:24]
    return f"ak_{u}_{tail}"


def _hash_key(plain: str) -> str:
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()


@router.post(
    "/generate",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new API key (secret is shown once only)",
)
async def generate_key(
    body: ApiKeyCreateRequest,
    claims: CurrentUser,
    repo: UserRepoDep,
) -> ApiKeyCreatedResponse:
    """
    Persist a new API key for the current user. The full secret is only
    returned in this response; the database stores a SHA-256 hash only.
    """
    try:
        uid = uuid.UUID(claims.sub)
    except ValueError as e:  # pragma: no cover
        raise UnauthorizedError("Invalid user id in token") from e
    plain = _generate_plain_key()
    key_hash = _hash_key(plain)
    prefix = plain[:16] if len(plain) >= 16 else plain
    row = await repo.create_api_key(
        user_id=uid,
        key_hash=key_hash,
        key_prefix=prefix,
        name=body.name,
    )
    return ApiKeyCreatedResponse(
        id=row.id,
        key=plain,
        key_prefix=row.key_prefix,
        name=row.name,
        created_at=_format_ts(row.created_at),
    )


@router.get(
    "/list",
    response_model=ApiKeyListResponse,
    summary="List non-revoked API key metadata (no raw secrets)",
)
async def list_keys(
    claims: CurrentUser,
    repo: UserRepoDep,
) -> ApiKeyListResponse:
    try:
        uid = uuid.UUID(claims.sub)
    except ValueError as e:  # pragma: no cover
        raise UnauthorizedError("Invalid user id in token") from e
    rows = await repo.list_api_keys(uid)
    return ApiKeyListResponse(items=[_row_to_out(r) for r in rows])


@router.delete(
    "/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke (soft delete) an API key",
    response_model=None,
)
async def delete_key(
    key_id: uuid.UUID,
    claims: CurrentUser,
    repo: UserRepoDep,
) -> None:
    try:
        uid = uuid.UUID(claims.sub)
    except ValueError as e:  # pragma: no cover
        raise UnauthorizedError("Invalid user id in token") from e
    ok = await repo.delete_api_key(uid, key_id)
    if not ok:
        raise NotFoundError("API key not found or already revoked")
