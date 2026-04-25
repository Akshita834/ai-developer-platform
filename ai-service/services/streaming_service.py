"""
Map streaming LLM text to Server-Sent Events (SSE) for FastAPI.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from starlette.responses import StreamingResponse

from services import gemini_service

logger = logging.getLogger(__name__)


def format_sse(data: dict[str, Any], *, event: str | None = None) -> str:
    """Build one SSE event block: optional ``event:`` and ``data:`` lines."""
    lines: list[str] = []
    if event is not None:
        lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data, ensure_ascii=False)}")
    lines.append("")
    return "\n".join(lines) + "\n"


async def sse_code_review_stream(
    code: str, language: str
) -> AsyncIterator[str]:
    """
    For each chunk from Gemini, emit a line formatted as the user requested::

        data: {"chunk": "word", "done": false}
        data: {"chunk": "", "done": true}
    """
    prompt = (
        f"Perform a concise code review for {language} code. "
        "Mention key issues, concrete suggestions, and an overall quality score 0-10. "
        "This content will be streamed: output plain sentences without JSON.\n\n"
        f"```\n{code}\n```"
    )
    try:
        async for piece in gemini_service.stream_generate(prompt):
            yield format_sse({"chunk": piece, "done": False})
    except Exception as e:  # noqa: BLE001
        logger.error("Stream failed: %s", e, exc_info=True)
        yield format_sse({"chunk": f"[error: {e!s}]", "done": True})
        return
    yield format_sse({"chunk": "", "done": True})


def sse_code_review_response(
    code: str, language: str
) -> StreamingResponse:
    return StreamingResponse(
        sse_code_review_stream(code, language),  # type: ignore[arg-type]
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


__all__ = ["format_sse", "sse_code_review_response"]
