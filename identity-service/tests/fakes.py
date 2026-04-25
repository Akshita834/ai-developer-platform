"""In-memory :class:`UserRepository` for fast unit tests (no database)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from database import ApiKeyRow, UserRow
from models import Tier


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class InMemoryUserRepository:
    """
    A minimal, async-compatible store for users and API keys.

    The methods mirror :class:`database.PostgresUserRepository` so production
    code paths are exercised in tests.
    """

    def __init__(self) -> None:
        self._users: dict[uuid.UUID, UserRow] = {}
        self._emails: dict[str, uuid.UUID] = {}
        self._keys: dict[uuid.UUID, ApiKeyRow] = {}

    async def create_user(
        self, email: str, password_hash: str, tier: Tier
    ) -> UserRow:
        e = email.lower().strip()
        if e in self._emails:
            msg = "Email already taken"
            raise ValueError(msg)
        uid = uuid.uuid4()
        now = _now()
        row = UserRow(
            id=uid,
            email=e,
            password_hash=password_hash,
            tier=tier.value,
            created_at=now,
            updated_at=now,
        )
        self._users[uid] = row
        self._emails[e] = uid
        return row

    async def get_user_by_email(self, email: str) -> UserRow | None:
        e = email.lower().strip()
        u = self._emails.get(e)
        if u is None:
            return None
        return self._users[u]

    async def get_user_by_id(self, user_id: uuid.UUID) -> UserRow | None:
        return self._users.get(user_id)

    async def create_api_key(
        self,
        user_id: uuid.UUID,
        key_hash: str,
        key_prefix: str,
        name: str | None,
    ) -> ApiKeyRow:
        now = _now()
        kid = uuid.uuid4()
        row = ApiKeyRow(
            id=kid,
            user_id=user_id,
            key_hash=key_hash,
            key_prefix=key_prefix,
            name=name,
            is_revoked=False,
            created_at=now,
        )
        self._keys[kid] = row
        return row

    async def list_api_keys(self, user_id: uuid.UUID) -> list[ApiKeyRow]:
        return [
            r
            for r in self._keys.values()
            if r.user_id == user_id and not r.is_revoked
        ]

    async def delete_api_key(self, user_id: uuid.UUID, key_id: uuid.UUID) -> bool:
        row = self._keys.get(key_id)
        if row is None or row.user_id != user_id:
            return False
        if row.is_revoked:
            return False
        self._keys[key_id] = ApiKeyRow(
            id=row.id,
            user_id=row.user_id,
            key_hash=row.key_hash,
            key_prefix=row.key_prefix,
            name=row.name,
            is_revoked=True,
            created_at=row.created_at,
        )
        return True
