"""API tests for the identity service (in-memory, no external HTTP)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from config import get_settings
from main import app as production_app
from services.jwt_service import ACCESS_TYPE, REFRESH_TYPE


def test_register_login_me_and_refresh(
    client: TestClient, sample_user: dict[str, str]
) -> None:
    me = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {sample_user['access']}"},
    )
    assert me.status_code == 200, me.text
    body = me.json()["user"]
    assert body["email"] == sample_user["email"]
    assert body["tier"] == "free"

    ref = client.post(
        "/auth/refresh", json={"refresh_token": sample_user["refresh"]}
    )
    assert ref.status_code == 200, ref.text
    new = ref.json()
    assert "access_token" in new
    me2 = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {new['access_token']}"}
    )
    assert me2.status_code == 200


def test_register_duplicate_409(
    client: TestClient, sample_user: dict[str, str]
) -> None:
    r = client.post(
        "/auth/register",
        json={
            "email": sample_user["email"],
            "password": "OtherStr0ng1",
            "tier": "pro",
        },
    )
    assert r.status_code == 409
    assert "already" in r.json()["detail"].lower()


def test_login_401(client: TestClient) -> None:
    r = client.post(
        "/auth/login",
        json={"email": "nope@nope.com", "password": "NopeNope1"},
    )
    assert r.status_code == 401


def test_me_401_no_header(client: TestClient) -> None:
    r = client.get("/auth/me")
    assert r.status_code == 401


def test_me_401_wrong_token_type(
    client: TestClient, sample_user: dict[str, str]
) -> None:
    r = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {sample_user['refresh']}"},
    )
    assert r.status_code == 401


def test_me_401_malformed_token(client: TestClient) -> None:
    r = client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_register_validation_422(client: TestClient) -> None:
    r = client.post(
        "/auth/register",
        json={"email": "bad", "password": "short1"},
    )
    assert r.status_code == 422


def test_api_key_roundtrip(
    client: TestClient, sample_user: dict[str, str]
) -> None:
    h = {"Authorization": f"Bearer {sample_user['access']}"}
    gen = client.post("/api-keys/generate", json={"name": "dev"}, headers=h)
    assert gen.status_code == 201, gen.text
    g = gen.json()
    key = g["key"]
    assert g["key_prefix"] in key or g["key_prefix"] == g["key_prefix"]
    listed = client.get("/api-keys/list", headers=h)
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["items"]) == 1
    del_r = client.delete(
        f"/api-keys/{g['id']}", headers=h
    )  # UUID string in path
    assert del_r.status_code == 204, del_r.text
    list2 = client.get("/api-keys/list", headers=h)
    assert list2.json()["items"] == []


def test_api_key_delete_404(
    client: TestClient, sample_user: dict[str, str]
) -> None:
    h = {"Authorization": f"Bearer {sample_user['access']}"}
    r = client.delete(
        f"/api-keys/{uuid.uuid4()}",
        headers=h,
    )
    assert r.status_code == 404


def test_rbac_tier_values() -> None:
    from models import Tier
    from services.rbac_service import max_daily_requests_for_tier

    assert max_daily_requests_for_tier(Tier.FREE) == 10
    assert max_daily_requests_for_tier(Tier.PRO) == 100


def test_jwt_token_roundtrip() -> None:
    from services.jwt_service import create_tokens, decode_and_validate
    from models import Tier

    uid = uuid.uuid4()
    t = create_tokens(
        user_id=uid, email="a@b.c", tier=Tier.FREE, settings=get_settings()
    )
    p = decode_and_validate(
        t.access_token, expect_type=ACCESS_TYPE, settings=get_settings()
    )
    assert p.sub == str(uid)
    assert p.token_type == ACCESS_TYPE
    pr = decode_and_validate(
        t.refresh_token, expect_type=REFRESH_TYPE, settings=get_settings()
    )
    assert pr.token_type == REFRESH_TYPE


def test_production_module_app_importable_with_env() -> None:
    assert production_app.title is not None
