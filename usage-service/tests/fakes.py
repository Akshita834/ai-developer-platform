"""In-memory usage repository and async Redis stand-in for tests."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any


@dataclass
class _Row:
    id: uuid.UUID
    user_id: uuid.UUID
    route: str | None
    tokens: int
    metadata: dict[str, Any]
    created_at: datetime = field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )


class InMemoryUsageRepository:
    """Duck-typed :class:`database.UsageRepository` for tests only."""

    def __init__(self) -> None:
        self._rows: list[_Row] = []

    async def insert_log(
        self,
        user_id: uuid.UUID,
        *,
        route: str | None,
        tokens: int,
        metadata: dict[str, Any],
    ) -> uuid.UUID:
        rid = uuid.uuid4()
        self._rows.append(
            _Row(
                id=rid,
                user_id=user_id,
                route=route,
                tokens=tokens,
                metadata=metadata,
            )
        )
        return rid

    async def aggregate_for_user(
        self, user_id: uuid.UUID
    ) -> tuple[int, int, list[tuple[date, int, int]]]:
        rows = [r for r in self._rows if r.user_id == user_id]
        total_r = len(rows)
        total_t = int(sum(r.tokens for r in rows))
        by_d: dict[date, tuple[int, int]] = {}
        for r in rows:
            d = r.created_at.astimezone(timezone.utc).date()
            pr, pt = by_d.get(d, (0, 0))
            by_d[d] = (pr + 1, pt + r.tokens)
        order = sorted(by_d.items(), key=lambda x: x[0], reverse=True)[:90]
        out: list[tuple[date, int, int]] = [
            (d, c, t) for d, (c, t) in order
        ]
        return total_r, total_t, out


class FakeAsyncRedis:
    """Minimal async Redis: ``get`` / ``incr`` / ``decr`` / ``expire`` / ``aclose``."""

    def __init__(self) -> None:
        self._kv: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self._kv.get(key)

    async def incr(self, key: str) -> int:
        cur = int(self._kv.get(key, "0"))
        cur += 1
        self._kv[key] = str(cur)
        return cur

    async def decr(self, key: str) -> int:
        cur = int(self._kv.get(key, "0"))
        cur -= 1
        self._kv[key] = str(cur)
        return cur

    async def expire(self, _key: str, _t: int) -> None:  # noqa: ARG002
        return

    async def aclose(self) -> None:  # noqa: ASYNC109
        return
