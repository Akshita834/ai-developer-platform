"""
ASGI middleware: require Bearer JWT for ``/usage/*`` (except :http:`/health` paths),
and enforce daily per-user request caps in Redis. ``GET /usage/remaining/{id}`` does
**not** consume a unit (read-only for quota check).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable

import redis.asyncio as aioredis
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from config import get_settings
from exceptions import RateLimitError, UnauthorizedError
from services.jwt_decode import decode_access_token
from services.rate_limiter import check_and_consume

logger = logging.getLogger(__name__)

_REMAINING = re.compile(r"^/usage/remaining/[0-9a-f-]{8,}/?$", re.IGNORECASE)


class UsageRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        p = request.url.path
        if p == "/health" or p.startswith("/openapi") or p in ("/docs", "/redoc"):
            return await call_next(request)
        if not p.startswith("/usage"):
            return await call_next(request)

        auth = request.headers.get("authorization")
        if not auth or not auth.lower().startswith("bearer "):
            return _json(401, "Not authenticated")
        token = auth.split(" ", 1)[1].strip()
        s = get_settings()
        try:
            payload = decode_access_token(
                token, secret=s.jwt_secret, algorithm=s.jwt_algorithm
            )
        except UnauthorizedError as e:
            return _json(401, e.message)
        except Exception as e:  # noqa: BLE001
            logger.debug("JWT error: %s", e)
            return _json(401, "Invalid access token")

        if request.method == "GET" and _REMAINING.match(p or ""):
            return await call_next(request)

        redis: aioredis.Redis = request.app.state.redis
        try:
            await check_and_consume(redis, payload.sub, payload.tier)
        except RateLimitError as e:
            return JSONResponse(
                status_code=429,
                content={"detail": e.message},
                headers={"Retry-After": str(e.retry_after)},
            )
        return await call_next(request)


def _json(code: int, msg: str) -> JSONResponse:
    return JSONResponse(status_code=code, content={"detail": msg})
