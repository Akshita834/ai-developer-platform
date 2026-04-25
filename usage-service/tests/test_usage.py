"""Usage service route and middleware tests (in-memory fakes, no I/O)."""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest

from config import get_settings
from main import create_test_app
from tests.conftest import auth_bearer
from tests.fakes import FakeAsyncRedis, InMemoryUsageRepository


def test_health_no_db() -> None:
    a = create_test_app(
        usage_repo=InMemoryUsageRepository(),
        redis_client=FakeAsyncRedis(),
    )
    from fastapi.testclient import TestClient

    with TestClient(a) as c:
        r = c.get("/health")
        assert r.status_code == 200


def test_stats_401(
    client: Any,
) -> None:
    r = client.get(f"/usage/stats/{uuid.uuid4()}")
    assert r.status_code == 401


def test_stats_403_wrong_user(
    client: Any, h: dict[str, str]
) -> None:
    other = str(uuid.uuid4())
    r = client.get(f"/usage/stats/{other}", headers=h)
    assert r.status_code == 403


def test_stats_200(
    client: Any, h: dict[str, str], user_id: str
) -> None:
    r = client.get(f"/usage/stats/{user_id}", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["total_requests"] == 0
    assert j["user_id"] == user_id


def test_tokens_200(
    client: Any, h: dict[str, str], user_id: str
) -> None:
    r = client.get(f"/usage/tokens/{user_id}", headers=h)
    assert r.status_code == 200
    assert r.json()["total_tokens"] == 0


def test_remaining_200(
    client: Any, h: dict[str, str], user_id: str
) -> None:
    r = client.get(f"/usage/remaining/{user_id}", headers=h)
    assert r.status_code == 200
    j = r.json()
    assert j["remaining"] == 5
    assert j["daily_limit"] == 5


def test_log_200(
    client: Any, h: dict[str, str], user_id: str
) -> None:
    body = {
        "user_id": user_id,
        "route": "/ai/code-review",
        "tokens": 42,
        "metadata": {"model": "gemini-1.5-flash"},
    }
    r = client.post("/usage/log", json=body, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    t = client.get(f"/usage/tokens/{user_id}", headers=h)
    assert t.json()["total_tokens"] == 42


def test_log_403_mismatched_user(
    client: Any, h: dict[str, str]
) -> None:
    r = client.post(
        "/usage/log",
        json={"user_id": str(uuid.uuid4()), "tokens": 1},
        headers=h,
    )
    assert r.status_code == 403


def test_log_422(
    client: Any, h: dict[str, str]
) -> None:
    r = client.post(
        "/usage/log",
        json={},
        headers=h,
    )
    assert r.status_code == 422


def test_rate_limit_429(
    user_id: str,
) -> None:
    old = os.environ.get("FREE_DAILY_REQUEST_LIMIT", "5")
    os.environ["FREE_DAILY_REQUEST_LIMIT"] = "1"
    get_settings.cache_clear()
    try:
        a = create_test_app(
            usage_repo=InMemoryUsageRepository(),
            redis_client=FakeAsyncRedis(),
        )
        h = auth_bearer(user_id, tier="free")
        from fastapi.testclient import TestClient

        with TestClient(a) as c:
            c.get(f"/usage/stats/{user_id}", headers=h)
            r2 = c.get(f"/usage/stats/{user_id}", headers=h)
        assert r2.status_code == 429
        assert "Retry-After" in r2.headers
    finally:
        os.environ["FREE_DAILY_REQUEST_LIMIT"] = old
        get_settings.cache_clear()
