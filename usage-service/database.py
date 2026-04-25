"""
PostgreSQL: durable usage and token log for aggregation endpoints.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from typing import Any, cast

import asyncpg
from config import get_settings

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS usage_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'api',
    route TEXT,
    tokens INT NOT NULL DEFAULT 0,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS usage_log_user_id_created
    ON usage_log (user_id, created_at DESC);
"""


async def init_db(conn: asyncpg.Connection) -> None:
    await conn.execute(SCHEMA)
    logger.info("usage_log schema is ready.")


async def create_pool() -> asyncpg.Pool:
    s = get_settings()
    return await asyncpg.create_pool(
        dsn=s.postgres_url,
        min_size=1,
        max_size=20,
    )


@dataclass(frozen=True, slots=True)
class UsageEventRow:
    id: uuid.UUID
    user_id: uuid.UUID
    route: str | None
    tokens: int
    created_at: datetime


class UsageRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool: asyncpg.Pool = pool

    async def insert_log(
        self,
        user_id: uuid.UUID,
        *,
        route: str | None,
        tokens: int,
        metadata: dict[str, Any],
    ) -> uuid.UUID:
        row = await self._pool.fetchrow(
            """
            INSERT INTO usage_log (user_id, event_type, route, tokens, metadata)
            VALUES ($1, 'api', $2, $3, $4::jsonb)
            RETURNING id
            """,
            user_id,
            route,
            tokens,
            json.dumps(metadata),
        )
        if row is None:
            msg = "insert failed"
            raise RuntimeError(msg)
        return cast("uuid.UUID", row["id"])

    async def aggregate_for_user(
        self, user_id: uuid.UUID
    ) -> tuple[int, int, list[tuple[date, int, int]]]:
        tot = await self._pool.fetchrow(
            """
            SELECT
              COUNT(*)::int AS c,
              COALESCE(SUM(tokens),0)::bigint AS t
            FROM usage_log
            WHERE user_id = $1
            """,
            user_id,
        )
        if tot is None:
            return 0, 0, []
        total_req: int = int(tot["c"])
        total_tok: int = int(tot["t"])
        by_day = await self._pool.fetch(
            """
            SELECT
              (created_at AT TIME ZONE 'UTC')::date AS d,
              COUNT(*)::int AS c,
              COALESCE(SUM(tokens),0)::bigint AS tok
            FROM usage_log
            WHERE user_id = $1
            GROUP BY 1
            ORDER BY 1 DESC
            LIMIT 90
            """,
            user_id,
        )
        out: list[tuple[date, int, int]] = []
        for r in by_day:
            out.append(
                (
                    cast("date", r["d"]),
                    int(r["c"]),
                    int(r["tok"]),
                )
            )
        return total_req, total_tok, out


__all__ = [
    "UsageRepository",
    "create_pool",
    "init_db",
]
