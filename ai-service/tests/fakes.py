"""
In-memory document store for unit tests (no PostgreSQL).
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from database import DocumentRow


@dataclass
class _Doc:
    id: uuid.UUID
    title: str
    content: str
    embedding: list[float]
    metadata: dict[str, Any]
    created_at: datetime = field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )


def _l2(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return float("inf")
    return float(math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b))))


class InMemoryDocumentStore:
    """Duck-typed stand-in for :class:`database.DocumentStore`."""

    def __init__(self) -> None:
        self._items: list[_Doc] = []

    async def insert_document(
        self,
        title: str,
        content: str,
        embedding: list[float],
        metadata: dict[str, Any] | None,
    ) -> uuid.UUID:
        i = _Doc(
            id=uuid.uuid4(),
            title=title,
            content=content,
            embedding=embedding,
            metadata=dict(metadata) if metadata else {},
        )
        self._items.append(i)
        return i.id

    async def search_vectors(
        self,
        query_vec: list[float],
        top_k: int,
        *,
        user_id: str | None = None,
    ) -> list[DocumentRow]:
        cands: list[_Doc] = self._items
        if user_id is not None:
            cands = [
                d
                for d in cands
                if (d.metadata or {}).get("user_id") in (user_id, str(user_id))
            ]
        scored: list[tuple[float, _Doc]] = [
            (_l2(query_vec, d.embedding), d) for d in cands
        ]
        scored.sort(key=lambda t: t[0])
        out: list[DocumentRow] = []
        for dist, d in scored[: top_k or 5]:
            out.append(
                DocumentRow(
                    id=d.id,
                    title=d.title,
                    content=d.content,
                    metadata=d.metadata,
                    created_at=d.created_at,
                    distance=dist,
                )
            )
        return out
