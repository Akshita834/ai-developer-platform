"""
Identity service: users, login, JWT, and API key management.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from config import get_settings
from database import (
    UserRepository,
    PostgresUserRepository,
    create_pool,
    init_db,
)
from exceptions import AppException
from routes import api_keys, auth

# Configure process-wide logging before other imports side-effect.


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
    log_level = getattr(logging, str(level).upper(), logging.INFO)
    root.setLevel(log_level)
    for name in (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "httpx",
        "asyncpg",
    ):
        logging.getLogger(name).setLevel(log_level)


_setup_logging()
logger = logging.getLogger("identity.main")


def create_app(
    *,
    override_user_repository: UserRepository | None = None,
) -> FastAPI:
    """
    Build a FastAPI application. When ``override_user_repository`` is set (tests),
    the database is not used and the provided in-memory store backs all routes.
    """
    if not override_user_repository:
        s = get_settings()
        app_title: str = s.app_name
    else:
        app_title = "identity-service"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if override_user_repository is not None:
            app.state.user_repository = override_user_repository
            app.state._in_memory = True
            logger.info("Using injected user repository (tests).")
        else:
            get_settings()
            pool = await create_pool()
            await init_db(pool)
            app.state.pool = pool
            app.state.user_repository = PostgresUserRepository(pool)
            app.state._in_memory = False
        try:
            yield
        finally:
            with contextlib.suppress(Exception):
                if not getattr(app.state, "_in_memory", False) and hasattr(
                    app.state, "pool"
                ):
                    await app.state.pool.close()
                    logger.info("AsyncPG pool closed.")

    app = FastAPI(
        title=app_title,
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.exception_handler(AppException)
    async def _app_error_handler(
        _request: Request, exc: AppException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": exc.errors(), "message": "Validation error"},
        )

    @app.get(
        "/health",
        tags=["health"],
        summary="Liveness and readiness check (used by Docker and orchestration)",
    )
    async def health() -> dict[str, Any]:
        return {"status": "ok", "service": "identity-service"}

    app.include_router(auth.router)
    app.include_router(api_keys.router)
    return app


# Uvicorn default: `uvicorn main:app --host 0.0.0.0 --port 8001`
app: FastAPI = create_app()
