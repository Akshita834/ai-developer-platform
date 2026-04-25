"""Environment and per-test FastAPI app with in-memory dependencies."""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timezone
from typing import Any, cast

os.environ.setdefault("POSTGRES_URL", "postgresql://user:pass@localhost/t")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("JWT_SECRET", "unit-test-usage-jwt-key-32bytes!!")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("FREE_DAILY_REQUEST_LIMIT", "5")
os.environ.setdefault("PRO_DAILY_REQUEST_LIMIT", "100")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import pytest
from jose import jwt as jose_jwt

from config import get_settings
from main import create_test_app
from services.jwt_decode import ACCESS
from tests.fakes import FakeAsyncRedis, InMemoryUsageRepository

get_settings.cache_clear()


def auth_bearer(
    sub: str,
    *,
    tier: str = "free",
) -> dict[str, str]:
    s = get_settings()
    token: str = cast(
        "str",
        jose_jwt.encode(
            {
                "sub": sub,
                "email": "u@u.com",
                "tier": tier,
                "token_type": ACCESS,
                "jti": "1",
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
def test_app() -> Any:
    get_settings.cache_clear()
    return create_test_app(
        usage_repo=InMemoryUsageRepository(),
        redis_client=FakeAsyncRedis(),
    )


@pytest.fixture
def client(test_app: Any) -> Any:
    from fastapi.testclient import TestClient

    with TestClient(test_app) as c:
        yield c


@pytest.fixture
def h(user_id: str) -> dict[str, str]:
    return auth_bearer(user_id, tier="free")
