"""
Retrieval-augmented generation: embed, search pgvector, answer with Gemini.

Uses :mod:`langchain_core.runnables` to compose an async retrieve → answer chain.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.runnables import Runnable, RunnableLambda

from database import DocumentRow, DocumentStore
from exceptions import UpstreamError
from models import (
    RAGAskResponse,
    RAGIngestResponse,
    RAGSearchRequest,
    RAGSearchResponse,
    RAGSearchResultItem,
)
from services import gemini_service, vector_service

logger = logging.getLogger(__name__)


def _row_to_result(r: DocumentRow) -> RAGSearchResultItem:
    preview = (r.content or "")[:800]
    return RAGSearchResultItem(
        doc_id=str(r.id),
        title=r.title,
        content_preview=preview,
        score=r.distance,
        metadata=dict(r.metadata) if r.metadata else {},
    )


async def run_rag_search(
    body: RAGSearchRequest, *, user_id: str, store: DocumentStore
) -> RAGSearchResponse:
    qvec = await vector_service.encode_one(body.query)
    rows = await store.search_vectors(
        qvec, body.top_k, user_id=user_id
    )
    return RAGSearchResponse(results=[_row_to_result(r) for r in rows])


def _context_from_rows(rows: list[DocumentRow]) -> str:
    parts: list[str] = []
    for i, r in enumerate(rows, start=1):
        head = f"---\n[doc {i}] title: {r.title}\n"
        head += f"{(r.content or '')[:6_000]}\n"
        parts.append(head)
    return "\n".join(parts) if parts else "(no documents retrieved)"


async def _chain_retrieve(
    data: dict[str, Any]
) -> dict[str, Any]:
    question: str = data["question"]
    top_k: int = int(data["top_k"])
    user_id: str = str(data["user_id"])
    store: DocumentStore = data["store"]
    qvec = await vector_service.encode_one(question)
    rows = await store.search_vectors(qvec, top_k, user_id=user_id)
    return {
        "question": question,
        "user_id": user_id,
        "store": store,
        "rows": rows,
    }


async def _chain_answer(
    data: dict[str, Any]
) -> RAGAskResponse:
    question: str = data["question"]
    rows: list[DocumentRow] = data["rows"]
    context = _context_from_rows(rows)
    prompt = (
        "You are a helpful assistant. Use ONLY the context below to answer.\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n"
        "Answer in clear prose. If the context is insufficient, say you do not know.\n"
    )
    try:
        answer = await gemini_service.generate_text(prompt)
    except UpstreamError:
        raise
    except Exception as e:  # noqa: BLE001
        raise UpstreamError(f"RAG answer failed: {e!s}") from e
    return RAGAskResponse(
        answer=answer,
        sources=[_row_to_result(r) for r in rows],
    )


def build_rag_ask_runnable() -> Runnable:  # type: ignore[type-arg]
    """
    Build a two-step LangChain pipeline: (retrieve rows) | (call Gemini for answer).
    """
    return RunnableLambda(_chain_retrieve) | RunnableLambda(_chain_answer)


_rag_ask: Runnable = build_rag_ask_runnable()


async def run_rag_ask(
    question: str, top_k: int, user_id: str, store: DocumentStore
) -> RAGAskResponse:
    return await _rag_ask.ainvoke(
        {
            "question": question,
            "top_k": top_k,
            "user_id": user_id,
            "store": store,
        }
    )


async def ingest_document(
    *,
    user_id: str,
    title: str,
    content: str,
    metadata: dict[str, Any],
    store: DocumentStore,
) -> RAGIngestResponse:
    """
    Embed ``title`` + ``content``, merge ``user_id`` into ``metadata``, insert row.
    """
    text = f"{title}\n\n{content}"
    if len(text) > 100_000:
        text = text[:100_000]
    vec = await vector_service.encode_one(text)
    meta = dict(metadata)
    meta["user_id"] = user_id
    doc_id = await store.insert_document(title, content, vec, meta)
    return RAGIngestResponse(doc_id=str(doc_id), vectors_stored=True)


__all__ = [
    "build_rag_ask_runnable",
    "ingest_document",
    "run_rag_ask",
    "run_rag_search",
]
