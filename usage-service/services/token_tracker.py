"""
Persist token and request usage events to PostgreSQL (see :class:`database.UsageRepository`).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from database import UsageRepository

logger = logging.getLogger(__name__)


async def record_usage_event(
    repo: UsageRepository,
    *,
    user_id: uuid.UUID,
    route: str | None,
    tokens: int,
    metadata: dict[str, Any],
) -> uuid.UUID:
    """
    Insert a single ``usage_log`` row and return its id.
    """
    return await repo.insert_log(
        user_id,
        route=route,
        tokens=tokens,
        metadata=metadata,
    )


__all__ = ["record_usage_event"]
