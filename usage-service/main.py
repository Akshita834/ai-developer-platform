"""
Usage service: token/accounting, daily rate limits (Redis), JWT-gated routes.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator, Callable
from typing import Any

import redis.asyncio as aioredis
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from config import get_settings
from database import UsageRepository, create_pool, init_db
from exceptions import AppException, RateLimitError
from middleware.usage_rate_limit import UsageRateLimitMiddleware
from routes import usage

logger = logging.getLogger(__name__)


def _setup_logging() -> None:
    level = os.environ.get("LOG_LEVEL", "INFO")
    root = logging.getLogger()
    if not root.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            )
        )
        root.addHandler(h)
    root.setLevel(getattr(logging, str(level).upper(), logging.INFO))


_setup_logging()


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()
    app.state.pool = await create_pool()
    async with app.state.pool.acquire() as conn:
        await init_db(conn)
    app.state.usage_repo = UsageRepository(app.state.pool)
    s = get_settings()
    app.state.redis = aioredis.from_url(
        s.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    logger.info("usage-service ready (Postgres + Redis).")
    try:
        yield
    finally:
        with contextlib.suppress(Exception):
            await app.state.redis.aclose()  # type: ignore[no-untyped-call]
        with contextlib.suppress(Exception):
            await app.state.pool.close()
        logger.info("usage-service shut down.")


def _core_app(
    title: str,
    lifespan: Callable[[Any], Any],
) -> FastAPI:
    app = FastAPI(
        title=title,
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.exception_handler(AppException)
    async def _app_exc(_: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content={"detail": exc.message}
        )

    @app.exception_handler(RateLimitError)
    async def _rate(_r: Request, exc: RateLimitError) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={"detail": exc.message},
            headers={"Retry-After": str(exc.retry_after)},
        )

    @app.exception_handler(RequestValidationError)
    async def _v(_r: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": exc.errors(), "message": "Validation error"},
        )

    @app.get("/health", tags=["health"], summary="Liveness for Docker / k8s")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "usage-service"}

    app.add_middleware(UsageRateLimitMiddleware)
    app.include_router(usage.router)
    return app


def create_app() -> FastAPI:
    s = get_settings()
    return _core_app(s.app_name, _lifespan)


def create_test_app(
    *,
    usage_repo: object,
    redis_client: object,
) -> FastAPI:
    """
    In-process app with injected repository + Redis fakes (no real DB in tests).
    """

    @asynccontextmanager
    async def _t(app: FastAPI) -> AsyncIterator[None]:
        app.state.pool = None
        app.state.usage_repo = usage_repo
        app.state.redis = redis_client
        get_settings()
        yield

    return _core_app("usage-service", _t)


app: FastAPI = create_app()

__all__ = ["app", "create_app", "create_test_app"]
