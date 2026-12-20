"""Integration: demo account, edition payload, ADMIN_PASSWORD_RESET (Phase C2)."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.core.auth import verify_password
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.models import Role, User
from app.seed import ensure_admin_user, ensure_demo_user
from tests.integration.helpers import admin_headers


DEMO_EMAIL = "phase-c2-demo@localhost"
DEMO_PASSWORD = "phase-c2-demo-password"


@pytest.fixture(autouse=True)
async def _dispose_engine_after():
    yield
    await engine.dispose()


async def _delete_user(email: str) -> None:
    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if row is not None:
            await db.delete(row)
            await db.commit()


@pytest.mark.integration
async def test_demo_mode_off_deactivates_existing_demo_user(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    await ensure_demo_user()

    monkeypatch.setattr(settings, "demo_mode", False)
    await ensure_demo_user()

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == DEMO_EMAIL))).scalar_one()
        assert user.is_active is False

    await _delete_user(DEMO_EMAIL)


@pytest.mark.integration
async def test_demo_mode_on_creates_viewer_active(monkeypatch):
    await _delete_user(DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    await ensure_demo_user()

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == DEMO_EMAIL))).scalar_one()
        assert user.is_active is True
        assert user.role == Role.VIEWER
        assert verify_password(DEMO_PASSWORD, user.hashed_password)

    await _delete_user(DEMO_EMAIL)


@pytest.mark.integration
async def test_demo_account_cannot_create_model(client, monkeypatch):
    await _delete_user(DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    await ensure_demo_user()

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": DEMO_EMAIL, "password": DEMO_PASSWORD},
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    r = await client.post(
        "/api/v1/models",
        json={"name": f"demo-deny-{uuid.uuid4().hex[:8]}", "owner": "qa"},
        headers=headers,
    )
    assert r.status_code == 403
    await _delete_user(DEMO_EMAIL)


@pytest.mark.integration
async def test_edition_demo_credentials_null_when_off(client, monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", False)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    r = await client.get("/api/v1/edition")
    assert r.status_code == 200
    assert r.json().get("demo_credentials") is None


@pytest.mark.integration
async def test_edition_demo_credentials_refused_on_production_shaped_deployment(
    client, monkeypatch
):
    """S4: DEMO_MODE alone must not publish a working password on prod-shaped hosts."""
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    monkeypatch.setattr(settings, "frontend_base_url", "https://hub.example.com")
    monkeypatch.setattr(settings, "api_public_url", "https://api.hub.example.com")
    r = await client.get("/api/v1/edition")
    assert r.status_code == 200
    demo = r.json().get("demo_credentials")
    assert demo is None, (
        f"production-shaped deployment must not publish demo_credentials; got {demo!r}"
    )


@pytest.mark.integration
async def test_edition_demo_credentials_when_on(client, monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:9000")
    monkeypatch.setattr(settings, "api_public_url", "http://localhost:9001")
    r = await client.get("/api/v1/edition")
    assert r.status_code == 200
    demo = r.json().get("demo_credentials")
    assert demo == {"email": DEMO_EMAIL, "password": DEMO_PASSWORD}


@pytest.mark.integration
async def test_admin_password_reset_flag_false_leaves_hash(monkeypatch):
    await ensure_admin_user()
    async with AsyncSessionLocal() as db:
        admin = (
            await db.execute(select(User).where(User.email == settings.admin_email))
        ).scalar_one()
        original = admin.hashed_password

    monkeypatch.setattr(settings, "admin_password_reset", False)
    monkeypatch.setattr(settings, "admin_password", "definitely-a-new-password-value")
    await ensure_admin_user()

    async with AsyncSessionLocal() as db:
        admin = (
            await db.execute(select(User).where(User.email == settings.admin_email))
        ).scalar_one()
        assert admin.hashed_password == original


@pytest.mark.integration
async def test_admin_password_reset_flag_true_replaces_hash(monkeypatch, caplog):
    await ensure_admin_user()
    original_password = settings.admin_password
    new_password = "one-shot-reset-password-9f3a"
    monkeypatch.setattr(settings, "admin_password_reset", True)
    monkeypatch.setattr(settings, "admin_password", new_password)
    await ensure_admin_user()

    async with AsyncSessionLocal() as db:
        admin = (
            await db.execute(select(User).where(User.email == settings.admin_email))
        ).scalar_one()
        assert verify_password(new_password, admin.hashed_password)

    assert any("ADMIN_PASSWORD_RESET applied" in r.message for r in caplog.records)

    # Restore the password sibling suites expect for admin login.
    monkeypatch.setattr(settings, "admin_password", original_password)
    monkeypatch.setattr(settings, "admin_password_reset", True)
    await ensure_admin_user()
    monkeypatch.setattr(settings, "admin_password_reset", False)


@pytest.mark.integration
async def test_demo_user_role_corrected_to_viewer_from_editor(monkeypatch):
    """An existing DEMO_EMAIL account with a higher role must be forced to viewer."""
    await _delete_user(DEMO_EMAIL)
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                email=DEMO_EMAIL,
                hashed_password="not-used",
                role=Role.EDITOR,
                full_name="Elevated Demo",
                is_active=True,
            )
        )
        await db.commit()

    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    await ensure_demo_user()

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == DEMO_EMAIL))).scalar_one()
        assert user.role == Role.VIEWER
        assert user.is_active is True
        assert verify_password(DEMO_PASSWORD, user.hashed_password)

    await _delete_user(DEMO_EMAIL)


@pytest.mark.integration
async def test_demo_user_password_refreshed_from_settings(monkeypatch):
    """Re-running ensure_demo_user with a new DEMO_PASSWORD must update the hash."""
    await _delete_user(DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", "first-demo-password-9f3a")
    await ensure_demo_user()

    refreshed = "second-demo-password-9f3a"
    monkeypatch.setattr(settings, "demo_password", refreshed)
    await ensure_demo_user()

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == DEMO_EMAIL))).scalar_one()
        assert verify_password(refreshed, user.hashed_password)
        assert not verify_password("first-demo-password-9f3a", user.hashed_password)

    await _delete_user(DEMO_EMAIL)


@pytest.mark.integration
async def test_ensure_demo_user_skips_when_mode_on_but_credentials_unset(
    monkeypatch, caplog
):
    """Product path: guard should refuse this, but seed must not invent an account."""
    await _delete_user(DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", "")
    monkeypatch.setattr(settings, "demo_password", "")
    await ensure_demo_user()

    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.email == DEMO_EMAIL))
        ).scalar_one_or_none()
        assert user is None

    assert any("ensure_demo_user skipped" in r.message for r in caplog.records)


@pytest.mark.integration
@pytest.mark.parametrize(
    "route",
    [
        "/api/v1/models",
        "/api/v1/datasets",
        "/api/v1/prompts",
        "/api/v1/applications",
        "/api/v1/tools",
        "/api/v1/artifacts",
        "/api/v1/modules",
    ],
)
async def test_demo_viewer_cannot_create_update_or_delete_each_asset_type(
    client, monkeypatch, route
):
    """Viewer demo must be refused on create/update/delete for every asset type."""
    await _delete_user(DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    await ensure_demo_user()

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": DEMO_EMAIL, "password": DEMO_PASSWORD},
    )
    assert login.status_code == 200, login.text
    demo_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    created_denied = await client.post(
        route,
        json={"name": f"demo-deny-{uuid.uuid4().hex[:8]}", "description": "viewer"},
        headers=demo_headers,
    )
    assert created_denied.status_code == 403, created_denied.text

    admin = await admin_headers(client)
    seed = await client.post(
        route,
        json={"name": f"demo-target-{uuid.uuid4().hex[:8]}", "description": "seed"},
        headers=admin,
    )
    assert seed.status_code == 201, seed.text
    asset_id = seed.json()["id"]

    patched = await client.patch(
        f"{route}/{asset_id}",
        json={"description": "demo must not mutate"},
        headers=demo_headers,
    )
    assert patched.status_code == 403, patched.text

    deleted = await client.delete(f"{route}/{asset_id}", headers=demo_headers)
    # Viewers are refused before route-specific delete semantics (403 or 405).
    assert deleted.status_code in (403, 405), deleted.text

    await _delete_user(DEMO_EMAIL)


@pytest.mark.integration
async def test_demo_viewer_cannot_administer_user_registration(client, monkeypatch):
    await _delete_user(DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    await ensure_demo_user()

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": DEMO_EMAIL, "password": DEMO_PASSWORD},
    )
    assert login.status_code == 200, login.text
    demo_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    register = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"demo-admin-{uuid.uuid4().hex[:6]}@example.com",
            "password": "ShouldNotWork9!",
            "role": "admin",
            "full_name": "Denied",
        },
        headers=demo_headers,
    )
    assert register.status_code == 403, register.text
    await _delete_user(DEMO_EMAIL)


@pytest.mark.integration
async def test_admin_password_reset_idempotent_across_two_boots(monkeypatch):
    """Two consecutive boots with the flag still true must leave a usable new hash."""
    await ensure_admin_user()
    original_password = settings.admin_password
    new_password = "idempotent-reset-password-9f3a"
    monkeypatch.setattr(settings, "admin_password_reset", True)
    monkeypatch.setattr(settings, "admin_password", new_password)

    await ensure_admin_user()
    await ensure_admin_user()

    async with AsyncSessionLocal() as db:
        admin = (
            await db.execute(select(User).where(User.email == settings.admin_email))
        ).scalar_one()
        assert verify_password(new_password, admin.hashed_password)

    monkeypatch.setattr(settings, "admin_password", original_password)
    monkeypatch.setattr(settings, "admin_password_reset", True)
    await ensure_admin_user()
    monkeypatch.setattr(settings, "admin_password_reset", False)


@pytest.mark.integration
async def test_edition_demo_credentials_is_sibling_of_login_branding(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_email", DEMO_EMAIL)
    monkeypatch.setattr(settings, "demo_password", DEMO_PASSWORD)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:9000")
    monkeypatch.setattr(settings, "api_public_url", "http://localhost:9001")
    r = await client.get("/api/v1/edition")
    assert r.status_code == 200
    body = r.json()
    assert "login_branding" in body
    assert "demo_credentials" in body
    assert isinstance(body["login_branding"], dict)
    assert "demo_credentials" not in body["login_branding"]
    assert body["demo_credentials"] == {
        "email": DEMO_EMAIL,
        "password": DEMO_PASSWORD,
    }
