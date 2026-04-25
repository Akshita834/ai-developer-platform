"""
Docstring and documentation generation for code snippets.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from deps import CurrentUser
from models import GenerateDocsRequest, GenerateDocsResponse
from services import gemini_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai", "docs"])


@router.post(
    "/generate-docs",
    response_model=GenerateDocsResponse,
    summary="Narrative documentation plus suggested docstrings / comments",
)
async def post_generate_docs(
    body: GenerateDocsRequest,
    _user: CurrentUser,
) -> GenerateDocsResponse:
    prompt = (
        f"Language: {body.language}.\n"
        "Return **only** JSON: "
        '{"documentation": "high-level description", '
        '"docstrings": "suggested docstrings or inline comment blocks"}\n\n'
        f"Code:\n{body.code}"
    )
    return await gemini_service.generate_json(
        prompt,
        GenerateDocsResponse,
    )
