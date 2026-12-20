"""Admin-only and auth-adjacent endpoints."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_demo_seed_admin_ok(client):
    h = await admin_headers(client)
    r = await client.post("/api/v1/demo/seed", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data.get("status") == "ok"


@pytest.mark.integration
async def test_analytics_events_admin(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/analytics/events", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)


@pytest.mark.integration
async def test_analytics_top_assets_admin(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/analytics/top-assets?event_type=view&limit=5", headers=h)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.integration
async def test_embed_backfill_admin(client):
    h = await admin_headers(client)
    r = await client.post("/api/v1/embed/backfill", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data.get("status") in ("ok", "skipped")


@pytest.mark.integration
async def test_create_api_key_and_use_for_me(client):
    h = await admin_headers(client)
    r = await client.post("/api/v1/auth/api-keys", json={"name": f"it-key-{uuid.uuid4().hex[:6]}"}, headers=h)
    assert r.status_code == 201, r.text
    key = r.json()["key"]
    assert key.startswith("ahub_")

    me = await client.get("/api/v1/auth/me", headers={"X-API-Key": key})
    assert me.status_code == 200
    assert "email" in me.json()


@pytest.mark.integration
async def test_register_user_admin(client):
    h = await admin_headers(client)
    email = f"viewer-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "test-password-123", "role": "viewer"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    assert r.json()["email"] == email

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "test-password-123"},
    )
    assert login.status_code == 200


@pytest.mark.integration
async def test_change_password_flow(client):
    h_admin = await admin_headers(client)
    email = f"pw-{uuid.uuid4().hex[:8]}@example.com"
    password_initial = "initial-pass-99"
    password_new = "new-pass-999"
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password_initial, "role": "viewer"},
        headers=h_admin,
    )
    assert r.status_code == 201, r.text
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password_initial},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    user_h = {"Authorization": f"Bearer {token}"}

    bad = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrong-password", "new_password": password_new},
        headers=user_h,
    )
    assert bad.status_code == 400

    ok = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": password_initial, "new_password": password_new},
        headers=user_h,
    )
    assert ok.status_code == 200, ok.text

    old_login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password_initial},
    )
    assert old_login.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password_new},
    )
    assert new_login.status_code == 200


@pytest.mark.integration
async def test_list_users_admin(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/auth/users", headers=h)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert isinstance(rows, list)
    assert len(rows) >= 1
    assert all("email" in u and "role" in u for u in rows)


@pytest.mark.integration
async def test_forgot_password_returns_ok_without_leak(client):
    r = await client.post("/api/v1/auth/forgot-password", json={"email": "unknown-address@example.com"})
    assert r.status_code == 200
    assert r.json().get("status") == "ok"


@pytest.mark.integration
async def test_edition_public_includes_mail_hints(client):
    r = await client.get("/api/v1/edition")
    assert r.status_code == 200
    data = r.json()
    assert data.get("edition") in ("community", "enterprise")
    assert "smtp_configured" in data
    assert isinstance(data.get("smtp_configured"), bool)
    assert "frontend_base_url" in data
    assert isinstance(data.get("frontend_base_url"), str)
    assert "login_branding" in data
    assert isinstance(data.get("login_branding"), dict)


@pytest.mark.integration
async def test_logout_ok(client):
    r = await client.post("/api/v1/auth/logout")
    assert r.status_code == 200
    assert r.json().get("status") == "ok"


@pytest.mark.integration
async def test_logout_revokes_only_the_presented_session(client):
    from app.core.config import settings

    async def login() -> dict[str, str]:
        response = await client.post(
            "/api/v1/auth/login",
            data={
                "username": settings.admin_email,
                "password": settings.admin_password,
            },
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    first_session = await login()
    second_session = await login()
    assert first_session != second_session

    logout = await client.post("/api/v1/auth/logout", headers=first_session)
    assert logout.status_code == 200, logout.text
    first_me = await client.get("/api/v1/auth/me", headers=first_session)
    second_me = await client.get("/api/v1/auth/me", headers=second_session)
    assert first_me.status_code == 401, first_me.text
    assert second_me.status_code == 200, second_me.text
