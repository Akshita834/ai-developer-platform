"""
Code review: structured JSON and streaming SSE.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from deps import CurrentUser
from models import CodeReviewRequest, CodeReviewResponse
from services import gemini_service
from services.streaming_service import sse_code_review_response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["ai", "code-review"])


@router.post(
    "/code-review",
    response_model=CodeReviewResponse,
    summary="Structured code review (issues, suggestions, score 0-10).",
)
async def post_code_review(
    body: CodeReviewRequest,
    _user: CurrentUser,
) -> CodeReviewResponse:
    prompt = (
        "You are a senior engineer. Analyse the following code. "
        "Return **only** JSON with this exact structure:\n"
        '{"issues": ["..."], "suggestions": ["..."], "score": <0-10 integer>}\n'
        f"Language: {body.language}\n\n{body.code}"
    )
    return await gemini_service.generate_json(
        prompt,
        CodeReviewResponse,
    )


@router.get(
    "/stream/code-review",
    summary="Stream a narrative code review (SSE, word by word).",
    response_class=StreamingResponse,
)
async def stream_code_review(
    _user: CurrentUser,
    code: str = Query(..., min_length=1, max_length=1_000_000),
    language: str = Query("python", min_length=1, max_length=64),
) -> StreamingResponse:
    return sse_code_review_response(code, language)
