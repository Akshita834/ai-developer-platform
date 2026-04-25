"""
Async PostgreSQL (asyncpg) + pgvector: ``documents`` table and similarity search.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, cast

import asyncpg
from pgvector.asyncpg import register_vector  # type: ignore[import-untyped]

from config import get_settings

logger = logging.getLogger(__name__)

_INIT_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY,
    title TEXT,
    content TEXT,
    embedding vector(384),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

INIT_SQL: str = _INIT_SQL


async def init_db(conn: asyncpg.Connection) -> None:
    await conn.execute(INIT_SQL)
    await register_vector(conn)
    logger.info("ai-service database schema (documents + vector) is ready.")


class DocumentRow:
    """A row from ``documents`` after a similarity query."""

    __slots__ = ("id", "title", "content", "metadata", "created_at", "distance")

    def __init__(
        self,
        id: uuid.UUID,
        title: str,
        content: str,
        metadata: dict[str, Any],
        created_at: datetime,
        distance: float | None = None,
    ) -> None:
        self.id: uuid.UUID = id
        self.title: str = title
        self.content: str = content
        self.metadata: dict[str, Any] = metadata
        self.created_at: datetime = created_at
        self.distance: float | None = distance


class DocumentStore:
    """Data access for document vectors."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool: asyncpg.Pool = pool

    async def insert_document(
        self,
        title: str,
        content: str,
        embedding: list[float],
        metadata: dict[str, Any] | None,
    ) -> uuid.UUID:
        if len(embedding) != 384:
            msg = f"Expected 384-dim embedding, got {len(embedding)}"
            raise ValueError(msg)
        doc_id = uuid.uuid4()
        meta: dict[str, Any] = dict(metadata) if metadata is not None else {}
        now = datetime.now(tz=timezone.utc)
        async with self._pool.acquire() as conn:
            await register_vector(conn)
            await conn.execute(
                """
                INSERT INTO documents (id, title, content, embedding, metadata, created_at)
                VALUES ($1, $2, $3, $4::vector, $5::jsonb, $6)
                """,
                doc_id,
                title,
                content,
                embedding,
                meta,
                now,
            )
        return doc_id

    async def search_vectors(
        self,
        query_vec: list[float],
        top_k: int,
        *,
        user_id: str | None = None,
    ) -> list[DocumentRow]:
        if len(query_vec) != 384:
            msg = f"Expected 384-dim vector, got {len(query_vec)}"
            raise ValueError(msg)
        top_k = max(1, min(100, top_k))
        async with self._pool.acquire() as conn:
            await register_vector(conn)
            if user_id is not None:
                rows = await conn.fetch(
                    """
                    SELECT id, title, content, metadata, created_at,
                           (embedding <-> $1::vector) AS dist
                    FROM documents
                    WHERE coalesce(metadata->>'user_id', '') = $3
                    ORDER BY embedding <-> $1::vector
                    LIMIT $2
                    """,
                    query_vec,
                    top_k,
                    user_id,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT id, title, content, metadata, created_at,
                           (embedding <-> $1::vector) AS dist
                    FROM documents
                    ORDER BY embedding <-> $1::vector
                    LIMIT $2
                    """,
                    query_vec,
                    top_k,
                )
        return [
            DocumentRow(
                id=cast("uuid.UUID", r["id"]),
                title=cast("str", r["title"] or ""),
                content=cast("str", r["content"] or ""),
                metadata=cast("dict", r["metadata"] or {}),
                created_at=cast("datetime", r["created_at"]),
                distance=float(r["dist"]) if r["dist"] is not None else None,
            )
            for r in rows
        ]


async def create_pool() -> asyncpg.Pool:
    s = get_settings()
    return await asyncpg.create_pool(dsn=s.postgres_url, min_size=1, max_size=20)


__all__ = [
    "DocumentRow",
    "DocumentStore",
    "create_pool",
    "init_db",
    "INIT_SQL",
]
