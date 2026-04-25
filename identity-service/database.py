"""PostgreSQL (asyncpg) connection pool, schema bootstrap, and user/API key data access.

The :class:`UserRepository` is also implemented by an in-memory test double; see
``tests/fakes.py``.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol, runtime_checkable

import asyncpg

from config import get_settings
from models import Tier

logger = logging.getLogger(__name__)

INIT_SQL = """
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'free' CHECK (tier IN ('free', 'pro')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key_hash TEXT NOT NULL UNIQUE,
    key_prefix TEXT NOT NULL,
    name TEXT,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_api_keys_user_id ON api_keys (user_id);
CREATE INDEX IF NOT EXISTS idx_users_email ON users (email);
"""


@dataclass(frozen=True, slots=True)
class UserRow:
    """A row from the ``users`` table."""

    id: uuid.UUID
    email: str
    password_hash: str
    tier: str
    created_at: datetime | None
    updated_at: datetime | None


@dataclass(frozen=True, slots=True)
class ApiKeyRow:
    """A row from the ``api_keys`` table."""

    id: uuid.UUID
    user_id: uuid.UUID
    key_hash: str
    key_prefix: str
    name: str | None
    is_revoked: bool
    created_at: datetime


@runtime_checkable
class UserRepository(Protocol):
    """Contract shared by the PostgreSQL and in-memory implementations."""

    async def create_user(
        self, email: str, password_hash: str, tier: Tier
    ) -> UserRow: ...

    async def get_user_by_email(self, email: str) -> UserRow | None: ...

    async def get_user_by_id(self, user_id: uuid.UUID) -> UserRow | None: ...

    async def create_api_key(
        self,
        user_id: uuid.UUID,
        key_hash: str,
        key_prefix: str,
        name: str | None,
    ) -> ApiKeyRow: ...

    async def list_api_keys(self, user_id: uuid.UUID) -> list[ApiKeyRow]: ...

    async def delete_api_key(self, user_id: uuid.UUID, key_id: uuid.UUID) -> bool: ...


class PostgresUserRepository:
    """asyncpg-backed implementation of :class:`UserRepository`."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool: asyncpg.Pool = pool

    async def create_user(
        self, email: str, password_hash: str, tier: Tier
    ) -> UserRow:
        row = await self._pool.fetchrow(
            """
            INSERT INTO users (email, password_hash, tier)
            VALUES ($1, $2, $3)
            RETURNING id, email, password_hash, tier, created_at, updated_at
            """,
            email.lower().strip(),
            password_hash,
            tier.value,
        )
        if row is None:
            msg = "Failed to create user"
            raise RuntimeError(msg)
        return UserRow(
            id=row["id"],
            email=row["email"],
            password_hash=row["password_hash"],
            tier=row["tier"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def get_user_by_email(self, email: str) -> UserRow | None:
        row = await self._pool.fetchrow(
            """
            SELECT id, email, password_hash, tier, created_at, updated_at
            FROM users
            WHERE email = $1
            """,
            email.lower().strip(),
        )
        if row is None:
            return None
        return UserRow(
            id=row["id"],
            email=row["email"],
            password_hash=row["password_hash"],
            tier=row["tier"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def get_user_by_id(self, user_id: uuid.UUID) -> UserRow | None:
        row = await self._pool.fetchrow(
            """
            SELECT id, email, password_hash, tier, created_at, updated_at
            FROM users
            WHERE id = $1
            """,
            user_id,
        )
        if row is None:
            return None
        return UserRow(
            id=row["id"],
            email=row["email"],
            password_hash=row["password_hash"],
            tier=row["tier"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def create_api_key(
        self,
        user_id: uuid.UUID,
        key_hash: str,
        key_prefix: str,
        name: str | None,
    ) -> ApiKeyRow:
        """Insert a pre-hashed key; the plain secret is never stored."""
        row = await self._pool.fetchrow(
            """
            INSERT INTO api_keys (user_id, key_hash, key_prefix, name)
            VALUES ($1, $2, $3, $4)
            RETURNING id, user_id, key_hash, key_prefix, name, is_revoked, created_at
            """,
            user_id,
            key_hash,
            key_prefix,
            name,
        )
        if row is None:
            msg = "Failed to create API key"
            raise RuntimeError(msg)
        return ApiKeyRow(
            id=row["id"],
            user_id=row["user_id"],
            key_hash=row["key_hash"],
            key_prefix=row["key_prefix"],
            name=row["name"],
            is_revoked=row["is_revoked"],
            created_at=row["created_at"],
        )

    async def list_api_keys(self, user_id: uuid.UUID) -> list[ApiKeyRow]:
        rows = await self._pool.fetch(
            """
            SELECT id, user_id, key_hash, key_prefix, name, is_revoked, created_at
            FROM api_keys
            WHERE user_id = $1 AND is_revoked = FALSE
            ORDER BY created_at DESC
            """,
            user_id,
        )
        return [
            ApiKeyRow(
                id=r["id"],
                user_id=r["user_id"],
                key_hash=r["key_hash"],
                key_prefix=r["key_prefix"],
                name=r["name"],
                is_revoked=r["is_revoked"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def delete_api_key(self, user_id: uuid.UUID, key_id: uuid.UUID) -> bool:
        res = await self._pool.execute(
            """
            UPDATE api_keys
            SET is_revoked = TRUE
            WHERE id = $1 AND user_id = $2
            """,
            key_id,
            user_id,
        )
        # asyncpg: "UPDATE 1" or "UPDATE 0"
        return res != "UPDATE 0"


async def init_db(pool: asyncpg.Pool) -> None:
    """Create tables and indexes if they do not exist."""
    await pool.execute(INIT_SQL)
    logger.info("Database schema ready")


async def create_pool() -> asyncpg.Pool:
    """Create a new asyncpg connection pool from settings (call once per app lifecycle)."""
    settings = get_settings()
    dsn = settings.asyncpg_dsn
    return await asyncpg.create_pool(
        dsn=dsn,
        min_size=1,
        max_size=20,
    )


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


# Used only for typing / optional export
__all__ = [
    "ApiKeyRow",
    "UserRow",
    "UserRepository",
    "PostgresUserRepository",
    "create_pool",
    "init_db",
]
