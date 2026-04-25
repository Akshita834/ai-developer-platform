"""
SQL optimisation suggestions via Gemini.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from deps import CurrentUser
from models import SqlOptimizeRequest, SqlOptimizeResponse
from services import gemini_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai", "sql"])


@router.post(
    "/sql-optimize",
    response_model=SqlOptimizeResponse,
    summary="Propose a rewritten query and a short explanation",
)
async def post_sql_optimize(
    body: SqlOptimizeRequest,
    _user: CurrentUser,
) -> SqlOptimizeResponse:
    ex = f"\nContext from developer: {body.explain}" if body.explain else ""
    prompt = (
        "You are a database performance expert. "
        "Return **only** JSON: "
        '{"optimized_query": "...", "explanation": "..."}\n\n'
        f"Original query:\n{body.query}{ex}"
    )
    return await gemini_service.generate_json(prompt, SqlOptimizeResponse)
