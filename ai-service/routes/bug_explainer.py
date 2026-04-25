"""
Error log analysis and fix suggestions.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from deps import CurrentUser
from models import BugExplainRequest, BugExplainResponse
from services import gemini_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai", "bugs"])


@router.post(
    "/bug-explain",
    response_model=BugExplainResponse,
    summary="Root cause, fix, and prevention from logs + optional code",
)
async def post_bug_explain(
    body: BugExplainRequest,
    _user: CurrentUser,
) -> BugExplainResponse:
    ctx = f"\nCode context:\n{body.code_context}" if body.code_context else ""
    prompt = (
        "Analyse the error log. Return **only** JSON: "
        '{"root_cause": "...", "fix": "...", "prevention": "..."}\n\n'
        f"Error log:\n{body.error_log}{ctx}"
    )
    return await gemini_service.generate_json(prompt, BugExplainResponse)
