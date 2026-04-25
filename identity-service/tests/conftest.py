"""Pytest fixtures: test app with in-memory store and required environment."""

from __future__ import annotations

import os
from collections.abc import Generator

# Set environment before any application imports that read configuration.
os.environ.setdefault("POSTGRES_URL", "postgresql://user:pass@localhost/ai")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("JWT_SECRET", "unit-test-jwt-secret-key-32b-long!!")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
os.environ.setdefault("REFRESH_TOKEN_EXPIRE_DAYS", "7")

import pytest
from config import get_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient
from main import create_app
from tests.fakes import InMemoryUserRepository


get_settings.cache_clear()


@pytest.fixture
def in_memory_repo() -> InMemoryUserRepository:
    """Fresh in-memory user/API key store per test function."""
    return InMemoryUserRepository()


@pytest.fixture
def test_app(in_memory_repo: InMemoryUserRepository) -> FastAPI:
    """
    A FastAPI app wired to the in-memory repository (no real PostgreSQL).
    """
    get_settings.cache_clear()
    return create_app(override_user_repository=in_memory_repo)


@pytest.fixture
def client(
    test_app: FastAPI, in_memory_repo: InMemoryUserRepository
) -> Generator[TestClient, None, None]:
    """
    Synchronous :class:`TestClient` for route tests, bound to the test app and
    memory repository.
    """
    with TestClient(test_app) as c:
        c.in_memory_repo = in_memory_repo  # type: ignore[attr-defined]
        yield c


@pytest.fixture
def sample_user(client: TestClient) -> dict[str, str]:
    """
    Register a user via HTTP and return tokens and credentials for that user.
    """
    email = "demo_user@example.com"
    password = "Str0ngP@ss1"
    r = client.post(
        "/auth/register",
        json={"email": email, "password": password, "tier": "free"},
    )
    assert r.status_code == 201, r.text
    data = r.json()
    return {
        "email": email,
        "password": password,
        "access": data["access_token"],
        "refresh": data["refresh_token"],
    }
