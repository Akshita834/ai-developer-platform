"""
Pytest fixtures: environment, in-memory store, and stubbed Gemini/vectors.
"""

from __future__ import annotations

import os
import sys
import uuid
from collections.abc import AsyncIterator, Generator
from datetime import datetime, timezone
from typing import Any, cast

# --- Environment before any service import ---
os.environ.setdefault("POSTGRES_URL", "postgresql://user:pass@localhost/ai")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault("JWT_SECRET", "unit-test-jwt-secret-key-32b-long!!")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("CELERY_BROKER_URL", "redis://localhost:6379/1")
os.environ.setdefault("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import pytest
from jose import jwt as jose_jwt

from config import get_settings
from main import create_app
from services.jwt_decode import ACCESS
from tests.fakes import InMemoryDocumentStore

get_settings.cache_clear()


def auth_header(*, sub: str) -> dict[str, str]:
    s = get_settings()
    token: str = cast(
        "str",
        jose_jwt.encode(
            {
                "sub": sub,
                "email": "t@example.com",
                "tier": "free",
                "token_type": ACCESS,
                "jti": "jti-1",
                "iat": int(datetime.now(tz=timezone.utc).timestamp()),
                "exp": 9_999_999_999,
            },
            s.jwt_secret,
            algorithm=s.jwt_algorithm,
        ),
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def in_memory_store() -> InMemoryDocumentStore:
    return InMemoryDocumentStore()


@pytest.fixture
def test_app(
    in_memory_store: InMemoryDocumentStore, monkeypatch: pytest.MonkeyPatch
) -> Any:
    get_settings.cache_clear()
    import services.vector_service as vs

    async def _emb(_t: str) -> list[float]:
        return [0.1] * 384

    monkeypatch.setattr(vs, "encode_one", _emb, raising=True)
    return create_app(override_doc_store=in_memory_store)


@pytest.fixture
def client(
    test_app: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator:
    from fastapi.testclient import TestClient
    from models import (
        BugExplainResponse,
        CodeReviewResponse,
        GenerateDocsResponse,
        SqlOptimizeResponse,
    )
    from services import gemini_service as ge

    async def _fake_json(
        prompt: str, response_model: type[Any], settings: Any = None
    ) -> Any:
        n = response_model.__name__
        if n == "CodeReviewResponse":
            return CodeReviewResponse(issues=["a"], suggestions=["b"], score=6)
        if n == "SqlOptimizeResponse":
            return SqlOptimizeResponse(optimized_query="SELECT 1", explanation="z")
        if n == "BugExplainResponse":
            return BugExplainResponse(root_cause="c", fix="f", prevention="p")
        if n == "GenerateDocsResponse":
            return GenerateDocsResponse(documentation="d", docstrings="s")
        raise AssertionError(f"unexpected {n}")

    async def _fake_text(prompt: str, settings: Any = None) -> str:
        return "grounded answer"

    async def _words(
        *a: Any, **kw: Any
    ) -> AsyncIterator[str]:
        for w in ("one", "two", "three"):
            yield w + " "

    monkeypatch.setattr(ge, "generate_json", _fake_json, raising=True)
    monkeypatch.setattr(ge, "generate_text", _fake_text, raising=True)
    monkeypatch.setattr(ge, "stream_generate", _words, raising=True)

    with TestClient(test_app) as c:
        yield c


@pytest.fixture
def h(client: Any, user_id: str) -> dict[str, str]:  # noqa: ARG001
    return auth_header(sub=user_id)
