"""
AI service: Gemini tools, RAG, streaming, and job status.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import asyncpg
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from config import get_settings
from database import DocumentStore, create_pool, init_db
from exceptions import AppException
from routes import (
    bug_explainer,
    code_review,
    doc_generator,
    jobs,
    rag,
    sql_optimizer,
)

# Module logger (after _setup_logging root has a handler)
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
    lv = getattr(logging, str(level).upper(), logging.INFO)
    root.setLevel(lv)


_setup_logging()


def _make_lifespan(override_doc_store: Any | None) -> Any:
    @asynccontextmanager
    async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
        get_settings()
        if override_doc_store is not None:
            app.state.doc_store = override_doc_store
            app.state.pool = None
            logger.info("ai-service using injected document store (tests).")
            yield
            return
        pool: asyncpg.Pool = await create_pool()
        app.state.pool = pool
        async with pool.acquire() as conn:
            await init_db(conn)
        app.state.doc_store = DocumentStore(pool)
        logger.info("ai-service is ready (pool + document store + pgvector).")
        try:
            yield
        finally:
            with contextlib.suppress(Exception):
                await pool.close()
                logger.info("AsyncPG pool closed.")

    return _lifespan


def create_app(override_doc_store: Any | None = None) -> FastAPI:
    s = get_settings()
    if override_doc_store is not None:
        title: str = "ai-service"
    else:
        title = s.app_name
    app = FastAPI(
        title=title,
        version="1.0.0",
        lifespan=_make_lifespan(override_doc_store),
    )

    @app.exception_handler(AppException)
    async def _app_exc(_: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )

    @app.exception_handler(RequestValidationError)
    async def _val(
        _r: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": exc.errors(), "message": "Validation error"},
        )

    @app.get("/health", tags=["health"], summary="Liveness for orchestration")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "ai-service"}

    app.include_router(code_review.router, dependencies=[])
    app.include_router(sql_optimizer.router, dependencies=[])
    app.include_router(bug_explainer.router, dependencies=[])
    app.include_router(doc_generator.router, dependencies=[])
    app.include_router(rag.router, dependencies=[])
    app.include_router(jobs.router, dependencies=[])
    return app


app: FastAPI = create_app()

__all__ = ["app", "create_app"]
