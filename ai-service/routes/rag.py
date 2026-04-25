"""
RAG: ingest documents, similarity search, grounded Q&A.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from deps import CurrentUser, DocStoreDep, UserId
from models import (
    RAGAskRequest,
    RAGAskResponse,
    RAGIngestRequest,
    RAGIngestResponse,
    RAGSearchRequest,
    RAGSearchResponse,
)
from services.rag_service import ingest_document, run_rag_ask, run_rag_search

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rag", tags=["rag"])


@router.post(
    "/ingest",
    response_model=RAGIngestResponse,
    summary="Embed and store a document for later search (scoped to the current user).",
)
async def post_ingest(
    body: RAGIngestRequest,
    _user: CurrentUser,
    user_id: UserId,
    store: DocStoreDep,
) -> RAGIngestResponse:
    return await ingest_document(
        user_id=str(user_id),
        title=body.title,
        content=body.content,
        metadata=body.metadata,
        store=store,
    )


@router.post(
    "/search",
    response_model=RAGSearchResponse,
    summary="Vector similarity search over the current user's documents.",
)
async def post_search(
    body: RAGSearchRequest,
    _user: CurrentUser,
    user_id: UserId,
    store: DocStoreDep,
) -> RAGSearchResponse:
    return await run_rag_search(
        body,
        user_id=str(user_id),
        store=store,
    )


@router.post(
    "/ask",
    response_model=RAGAskResponse,
    summary="Answer a question using retrieved context + Gemini.",
)
async def post_ask(
    body: RAGAskRequest,
    _user: CurrentUser,
    user_id: UserId,
    store: DocStoreDep,
) -> RAGAskResponse:
    return await run_rag_ask(
        body.question,
        body.top_k,
        str(user_id),
        store,
    )
