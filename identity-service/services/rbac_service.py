"""Role- and tier-based access helpers.

Daily request limits (Free vs Pro) are enforced in the **usage** service; this
module encodes the canonical limits so the identity service can embed the tier
in JWT claims and return consistent limit metadata in documentation responses.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import IntEnum, StrEnum

from models import Tier

logger = logging.getLogger(__name__)


class UserRole(StrEnum):
    """Reserved for future use (e.g. admin, service accounts)."""

    USER = "user"
    SERVICE = "service"


@dataclass(frozen=True, slots=True)
class TierLimits:
    """Numeric limits associated with a subscription tier."""

    max_daily_requests: int
    name: str


class LimitCode(IntEnum):
    """Index codes for different resource limits (extensible)."""

    DAILY_REQUESTS = 1


# Canonical limits: Free 10, Pro 100 (per spec).
FREE_DAILY_REQUEST_LIMIT: int = 10
PRO_DAILY_REQUEST_LIMIT: int = 100


def get_tier_limits(tier: Tier) -> TierLimits:
    """
    Return the :class:`TierLimits` for a subscription tier.

    Parameters:
        tier: The user's :class:`Tier` value.

    Returns:
        TierLimits with ``max_daily_requests`` used by the usage service and
        rate limiter in Redis.
    """
    if tier is Tier.FREE:
        return TierLimits(
            max_daily_requests=FREE_DAILY_REQUEST_LIMIT,
            name="free",
        )
    if tier is Tier.PRO:
        return TierLimits(
            max_daily_requests=PRO_DAILY_REQUEST_LIMIT,
            name="pro",
        )
    # Exhaustive: Tier is StrEnum; guard for type checkers
    msg = f"Unknown tier: {tier!r}"
    raise ValueError(msg)


def max_daily_requests_for_tier(tier: Tier) -> int:
    """
    Return the maximum number of API requests a user in ``tier`` may make per
    calendar day (UTC) before receiving HTTP 429 from the usage service.
    """
    return get_tier_limits(tier).max_daily_requests


__all__ = [
    "FREE_DAILY_REQUEST_LIMIT",
    "LimitCode",
    "PRO_DAILY_REQUEST_LIMIT",
    "TierLimits",
    "UserRole",
    "get_tier_limits",
    "max_daily_requests_for_tier",
]
