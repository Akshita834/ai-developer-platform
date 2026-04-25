"""
Daily per-user request caps using Redis INCR and UTC calendar days.

Key pattern: ``rate:{user_id}:{YYYY-MM-DD}`` (date in UTC). Keys get a TTL of
roughly two days as a safety net.
"""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta, timezone
from typing import TypeAlias

import redis.asyncio as aioredis
from config import Settings, get_settings
from exceptions import RateLimitError

logger = logging.getLogger(__name__)

RedisClient: TypeAlias = aioredis.Redis


def _utc_today() -> str:
    return datetime.now(tz=timezone.utc).date().isoformat()


def _seconds_until_next_utc_midnight() -> int:
    now = datetime.now(tz=timezone.utc)
    nxt = datetime.combine(
        (now + timedelta(days=1)).date(),
        time.min,
        tzinfo=timezone.utc,
    )
    delta = nxt - now
    s = int(delta.total_seconds())
    return max(1, s)


def seconds_until_next_utc_midnight() -> int:
    """Seconds from now until the next 00:00:00 UTC."""
    return _seconds_until_next_utc_midnight()


def next_utc_midnight() -> datetime:
    """Datetime of the next UTC midnight (exclusive reset boundary)."""
    return datetime.now(tz=timezone.utc) + timedelta(
        seconds=_seconds_until_next_utc_midnight()
    )


def limit_for_tier(tier: str, settings: Settings | None = None) -> int:
    s = settings or get_settings()
    t = (tier or "free").lower()
    if t in ("pro", "paid"):
        return s.pro_daily_request_limit
    return s.free_daily_request_limit


def _rate_key(user_id: str, day: str) -> str:
    return f"rate:{user_id}:{day}"


async def get_used_today(redis: RedisClient, user_id: str) -> int:
    key = _rate_key(str(user_id), _utc_today())
    v = await redis.get(key)
    if v is None:
        return 0
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


async def check_and_consume(redis: RedisClient, user_id: str, tier: str) -> None:
    """
    Increment today's counter; if the new value is above the user's tier
    limit, roll back the increment and raise :class:`RateLimitError` with
    ``retry_after`` in seconds (for the ``Retry-After`` header).
    """
    s = get_settings()
    cap = limit_for_tier(tier, s)
    if cap <= 0:
        return
    k = _rate_key(str(user_id), _utc_today())
    n = int(await redis.incr(k))  # type: ignore[no-untyped-call, misc]
    if n == 1:
        await redis.expire(k, _seconds_until_next_utc_midnight() + 86400)
    if n > cap:
        await redis.decr(k)
        ra = _seconds_until_next_utc_midnight()
        msg = (
            f"Daily request limit of {cap} for your tier is exceeded. "
            "Resets at next UTC midnight."
        )
        raise RateLimitError(msg, retry_after=ra)
    return None


__all__ = [
    "RedisClient",
    "check_and_consume",
    "get_used_today",
    "limit_for_tier",
    "next_utc_midnight",
    "seconds_until_next_utc_midnight",
]
