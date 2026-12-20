"""Integration tests for auth API (login, me)."""
import pytest
from app.core.config import settings


@pytest.mark.integration
async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["version"] == settings.app_version
    assert data["edition"] == settings.edition
    assert r.headers["X-AIHub-Edition"] == settings.edition
    assert "timestamp" in data


@pytest.mark.integration
async def test_edition(client):
    r = await client.get("/api/v1/edition")
    assert r.status_code == 200
    assert r.json()["edition"] in ("community", "enterprise")
    assert r.headers["X-AIHub-Edition"] == r.json()["edition"]


@pytest.mark.integration
async def test_login_success(client):
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data


@pytest.mark.integration
async def test_login_wrong_password(client):
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": "wrong"},
    )
    assert r.status_code == 401


@pytest.mark.integration
async def test_me_unauthorized(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401


@pytest.mark.integration
async def test_me_authorized(client):
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    r = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["email"] == settings.admin_email


async def _login(client, email: str, password: str) -> str:
    r = await client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.mark.integration
async def test_change_password_revokes_earlier_tokens(client):
    import uuid

    admin = await _login(client, settings.admin_email, settings.admin_password)
    email = f"pwchange-{uuid.uuid4().hex[:8]}@example.com"
    created = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "first-password-1", "role": "viewer"},
        headers={"Authorization": f"Bearer {admin}"},
    )
    assert created.status_code == 201, created.text
    first = await _login(client, email, "first-password-1")
    second = await _login(client, email, "first-password-1")

    changed = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "first-password-1", "new_password": "second-password-2"},
        headers={"Authorization": f"Bearer {first}"},
    )
    assert changed.status_code == 200, changed.text
    fresh = changed.json()["access_token"]

    for old in (first, second):
        r = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old}"})
        assert r.status_code == 401
    r = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh}"})
    assert r.status_code == 200
    assert r.json()["email"] == email
