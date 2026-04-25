"""
Pydantic v2 request/response models and JWT claim types.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AccessTokenPayload(BaseModel):
    """Claims on a valid *access* JWT from the identity service."""

    model_config = ConfigDict(extra="ignore")

    sub: str
    email: EmailStr
    tier: str = "free"  # identity may only issue "free" | "pro"
    token_type: str = "access"
    jti: str | None = None
    exp: int | None = None


# --- /ai: code review ---


class CodeReviewRequest(BaseModel):
    code: str = Field(min_length=1, max_length=1_000_000)
    language: str = Field(
        default="python",
        min_length=1,
        max_length=64,
        description="Syntax / language hint, e.g. 'python' or 'typescript'.",
    )


class CodeReviewResponse(BaseModel):
    issues: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    score: int = Field(ge=0, le=10, description="0–10 code quality / risk score.")


# --- /ai: sql ---


class SqlOptimizeRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1_000_000)
    explain: str = Field(
        default="",
        max_length=100_000,
        description="Optional description of the performance problem.",
    )


class SqlOptimizeResponse(BaseModel):
    optimized_query: str
    explanation: str


# --- /ai: bug explainer ---


class BugExplainRequest(BaseModel):
    error_log: str = Field(min_length=1, max_length=1_000_000)
    code_context: str = Field(default="", max_length=1_000_000)


class BugExplainResponse(BaseModel):
    root_cause: str
    fix: str
    prevention: str


# --- /ai: docs ---


class GenerateDocsRequest(BaseModel):
    code: str = Field(min_length=1, max_length=1_000_000)
    language: str = Field(default="python", min_length=1, max_length=64)


class GenerateDocsResponse(BaseModel):
    documentation: str
    docstrings: str


# --- RAG ---


class RAGIngestRequest(BaseModel):
    title: str = Field(min_length=1, max_length=2_000)
    content: str = Field(min_length=1, max_length=2_000_000)
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Arbitrary key/value; server merges user scoping.",
    )


class RAGIngestResponse(BaseModel):
    doc_id: str
    vectors_stored: bool


class RAGSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10_000)
    top_k: int = Field(default=5, ge=1, le=50)


class RAGSearchResultItem(BaseModel):
    doc_id: str
    title: str
    content_preview: str
    score: float | None = Field(
        default=None, description="L2 distance to query embedding; lower is closer."
    )
    metadata: dict[str, Any] = Field(default_factory=dict)


class RAGSearchResponse(BaseModel):
    results: list[RAGSearchResultItem]


class RAGAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=20_000)
    top_k: int = Field(default=3, ge=1, le=20)


class RAGAskResponse(BaseModel):
    answer: str
    sources: list[RAGSearchResultItem]


# --- jobs ---


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    result: Any | None = None
    error: str | None = None
