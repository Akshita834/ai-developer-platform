"""
Celery tasks: heavy RAG ingestion and long-form doc generation (mirrors HTTP routes).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from celery_entry import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="ingest_document_task", bind=True)
def ingest_document_task(
    self: Any,
    user_id: str,
    title: str,
    content: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Background document embedding + insert (same logic as ``POST /rag/ingest``)."""
    from database import DocumentStore, create_pool, init_db
    from services.rag_service import ingest_document

    async def _run() -> dict[str, Any]:
        pool = await create_pool()
        try:
            async with pool.acquire() as conn:
                await init_db(conn)
            store = DocumentStore(pool)
            res = await ingest_document(
                user_id=user_id,
                title=title,
                content=content,
                metadata=metadata,
                store=store,
            )
            return res.model_dump()
        finally:
            await pool.close()

    return asyncio.run(_run())


@celery_app.task(name="generate_docs_task", bind=True)
def generate_docs_task(
    self: Any,
    code: str,
    language: str,
    _user_id: str,
) -> dict[str, Any]:
    """Background documentation generation (same prompt as ``POST /ai/generate-docs``)."""
    from models import GenerateDocsResponse
    from services import gemini_service

    async def _run() -> dict[str, Any]:
        prompt = (
            f"Language: {language}.\n"
            "Return **only** JSON: "
            '{"documentation": "high-level description", '
            '"docstrings": "suggested docstrings or inline comment blocks"}\n\n'
            f"Code:\n{code}"
        )
        r = await gemini_service.generate_json(prompt, GenerateDocsResponse)
        return r.model_dump()

    return asyncio.run(_run())
