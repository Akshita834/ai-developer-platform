"""
Usage statistics, token totals, event logging, and remaining quota.
"""

from __future__ import annotations

import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request

from database import UsageRepository
from deps import CurrentUser, PathUserId
from exceptions import ForbiddenError
from models import (
    DayStat,
    LogOut,
    RemainingOut,
    TokensOut,
    UsageLogIn,
    UsageStatsOut,
)
from services import rate_limiter
from services.token_tracker import record_usage_event

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/usage", tags=["usage"])


def get_repo(request: Request) -> UsageRepository:
    return request.app.state.usage_repo  # type: ignore[no-any-return]


def _redis(request: Request) -> rate_limiter.RedisClient:
    return request.app.state.redis  # type: ignore[no-any-return]


Repo = Annotated[UsageRepository, Depends(get_repo)]
RedisDep = Annotated[rate_limiter.RedisClient, Depends(_redis)]


def _tier_label(tier: str) -> Literal["free", "pro"]:
    t = (tier or "free").lower()
    if t in ("pro", "paid"):
        return "pro"
    return "free"


@router.get(
    "/stats/{user_id}",
    response_model=UsageStatsOut,
    summary="Aggregated request counts and tokens, grouped by day (UTC).",
)
async def get_stats(
    user_id: PathUserId,
    repo: Repo,
) -> UsageStatsOut:
    total_r, total_t, rows = await repo.aggregate_for_user(user_id)
    by_day: list[DayStat] = [
        DayStat(day=d, requests=c, tokens=t) for d, c, t in rows
    ]
    return UsageStatsOut(
        user_id=str(user_id),
        total_requests=total_r,
        total_tokens=total_t,
        by_day=by_day,
    )


@router.get(
    "/tokens/{user_id}",
    response_model=TokensOut,
    summary="Total tokens and per-day token sums.",
)
async def get_tokens(
    user_id: PathUserId,
    repo: Repo,
) -> TokensOut:
    _tr, tot_t, rows = await repo.aggregate_for_user(user_id)
    by_day: list[DayStat] = [
        DayStat(day=d, requests=c, tokens=t) for d, c, t in rows
    ]
    return TokensOut(
        user_id=str(user_id),
        total_tokens=tot_t,
        by_day=by_day,
    )


@router.get(
    "/remaining/{user_id}",
    response_model=RemainingOut,
    summary="Remaining requests in the current UTC day (does not spend quota).",
)
async def get_remaining(
    user_id: PathUserId,
    payload: CurrentUser,
    redis: RedisDep,
) -> RemainingOut:
    lim = rate_limiter.limit_for_tier(payload.tier)
    used = await rate_limiter.get_used_today(redis, str(user_id))
    rem = max(0, lim - used)
    return RemainingOut(
        user_id=str(user_id),
        tier=_tier_label(payload.tier),
        daily_limit=lim,
        used_today=used,
        remaining=rem,
        resets_at_utc=rate_limiter.next_utc_midnight(),
    )


@router.post(
    "/log",
    response_model=LogOut,
    summary="Record a usage event (tokens and optional route metadata).",
)
async def post_log(
    body: UsageLogIn,
    payload: CurrentUser,
    repo: Repo,
) -> LogOut:
    if body.user_id != uuid.UUID(payload.sub):
        raise ForbiddenError("user_id must match the authenticated user")
    rid = await record_usage_event(
        repo,
        user_id=body.user_id,
        route=body.route,
        tokens=body.tokens,
        metadata=body.metadata,
    )
    return LogOut(ok=True, id=str(rid))
