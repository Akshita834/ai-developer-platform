"""
AI service API tests: mocked Gemini, in-memory store, no real Postgres or Redis.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from main import create_app
from tests.fakes import InMemoryDocumentStore


def test_health_no_auth() -> None:
    from fastapi.testclient import TestClient

    with TestClient(create_app(override_doc_store=InMemoryDocumentStore())) as c:
        r = c.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


def test_code_review_401(
    client: Any,
) -> None:
    r = client.post("/ai/code-review", json={"code": "a = 1", "language": "python"})
    assert r.status_code == 401


def test_code_review_422(client: Any, h: dict[str, str]) -> None:
    r = client.post("/ai/code-review", json={"code": ""}, headers=h)
    assert r.status_code == 422


def test_code_review_200(
    client: Any, h: dict[str, str]
) -> None:
    r = client.post(
        "/ai/code-review",
        json={"code": "a = 1", "language": "python"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert "score" in j
    assert j["issues"] == ["a"]


def test_sql_optimize_200(
    client: Any, h: dict[str, str]
) -> None:
    r = client.post(
        "/ai/sql-optimize",
        json={"query": "SELECT 1", "explain": "slow"},
        headers=h,
    )
    assert r.status_code == 200
    assert "optimized_query" in r.json()


def test_bug_explain_200(
    client: Any, h: dict[str, str]
) -> None:
    r = client.post(
        "/ai/bug-explain",
        json={"error_log": "TypeError: x", "code_context": "f()"},
        headers=h,
    )
    assert r.status_code == 200
    assert r.json()["root_cause"] == "c"


def test_generate_docs_200(
    client: Any, h: dict[str, str]
) -> None:
    r = client.post(
        "/ai/generate-docs",
        json={"code": "def f(): pass", "language": "python"},
        headers=h,
    )
    assert r.status_code == 200
    assert r.json()["docstrings"] == "s"


def test_rag_ingest_search_ask(
    client: Any, h: dict[str, str], user_id: str, in_memory_store: InMemoryDocumentStore
) -> None:
    r1 = client.post(
        "/rag/ingest",
        json={"title": "A", "content": "pytorch", "metadata": {"x": 1}},
        headers=h,
    )
    assert r1.status_code == 200, r1.text
    assert "doc_id" in r1.json()
    r2 = client.post(
        "/rag/search",
        json={"query": "ml", "top_k": 3},
        headers=h,
    )
    assert r2.status_code == 200, r2.text
    r3 = client.post(
        "/rag/ask",
        json={"question": "What is the doc about?", "top_k": 2},
        headers=h,
    )
    assert r3.status_code == 200, r3.text
    assert "answer" in r3.json()


def test_rag_401(
    client: Any,
) -> None:
    r = client.post("/rag/ingest", json={"title": "A", "content": "b"})
    assert r.status_code == 401


def test_stream_get(
    client: Any, h: dict[str, str]
) -> None:
    r = client.get(
        "/ai/stream/code-review",
        params={"code": "x=1", "language": "python"},
        headers=h,
    )
    assert r.status_code == 200
    assert "data:" in r.text
    data_lines = [ln for ln in r.text.splitlines() if ln.startswith("data: ")]
    assert len(data_lines) >= 2
    for ln in data_lines:
        if '"done": true' in ln or '"done": true' in ln.replace(" ", ""):
            payload = ln[ln.index("data: ") + len("data: ") :].strip()
            o = json.loads(payload)
            assert o.get("done") is True
            break
    else:  # pragma: no cover
        raise AssertionError("no terminal SSE chunk with done: true")


def test_job_status_200(
    client: Any, h: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import MagicMock

    m = MagicMock()
    m.state = "SUCCESS"
    m.id = "task-1"
    m.result = {"doc_id": "x", "vectors_stored": True}
    m.info = None

    def _fake(jid: str, app: Any = None) -> Any:
        m.id = jid
        return m

    monkeypatch.setattr("routes.jobs.AsyncResult", _fake)

    r = client.get(
        "/jobs/task-1/status",
        headers=h,
    )
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "completed"
    assert j["result"] is not None


def test_job_401() -> None:
    from fastapi.testclient import TestClient

    with TestClient(create_app(override_doc_store=InMemoryDocumentStore())) as c:  # type: ignore[arg-type]
        r = c.get(f"/jobs/{uuid.uuid4()!s}/status")
        assert r.status_code == 401
