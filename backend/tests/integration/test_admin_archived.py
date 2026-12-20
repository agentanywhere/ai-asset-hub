"""Integration tests for GET /api/v1/admin/archived."""

from __future__ import annotations

import uuid

import pytest

from app.core.config import settings
from tests.integration.helpers import admin_headers

pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:8]


async def _login(client, email: str, password: str) -> dict[str, str]:
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _register_role(client, admin_h: dict[str, str], role: str) -> tuple[str, str, dict[str, str]]:
    email = f"{role}-{_uid()}@example.com"
    password = "test-password-12345678"
    reg = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email, "password": password, "role": role},
    )
    assert reg.status_code == 201, reg.text
    return email, password, await _login(client, email, password)


ARCHIVE_CREATE = {
    "models": lambda s: {"name": f"arch-model-{s}", "description": "archived admin test"},
    "datasets": lambda s: {"name": f"arch-dataset-{s}", "description": "archived admin test"},
    "prompts": lambda s: {
        "name": f"arch-prompt-{s}",
        "description": "archived admin test",
        "initial_version": {"version": "1.0", "template": "hello {{x}}", "variables": ["x"]},
    },
    "applications": lambda s: {"name": f"arch-app-{s}", "description": "archived admin test"},
    "tools": lambda s: {"name": f"arch-tool-{s}", "description": "archived admin test"},
    "artifacts": lambda s: {"name": f"arch-artifact-{s}", "description": "archived admin test"},
    "modules": lambda s: {"name": f"arch-module-{s}", "description": "archived admin test"},
}


@pytest.mark.integration
@pytest.mark.skipif(
    settings.edition != "enterprise",
    reason="Cross-organisation archive isolation is Commercial",
)
async def test_org_admin_does_not_see_other_org_archived_assets(client, monkeypatch):
    """Tenant isolation: org A admin must not see org B archived catalogue rows."""
    monkeypatch.setattr(settings, "edition", "enterprise")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "organization")
    monkeypatch.setattr(settings, "tenant_admin_bypass", False)

    admin_h = await admin_headers(client)
    slug_a = f"arch-a-{_uid()}"
    slug_b = f"arch-b-{_uid()}"
    org_a = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Archive Org A", "slug": slug_a},
        headers=admin_h,
    )
    org_b = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Archive Org B", "slug": slug_b},
        headers=admin_h,
    )
    assert org_a.status_code == 201, org_a.text
    assert org_b.status_code == 201, org_b.text
    org_a_id = org_a.json()["id"]
    org_b_id = org_b.json()["id"]

    email_a = f"admin-a-{_uid()}@example.com"
    email_b = f"editor-b-{_uid()}@example.com"
    password = "test-password-12345678"

    reg_a = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_a, "password": password, "role": "admin"},
    )
    reg_b = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_b, "password": password, "role": "editor"},
    )
    assert reg_a.status_code == 201, reg_a.text
    assert reg_b.status_code == 201, reg_b.text
    user_a_id = reg_a.json()["id"]
    user_b_id = reg_b.json()["id"]

    pa = await client.patch(
        f"/api/v1/enterprise/users/{user_a_id}",
        headers=admin_h,
        json={"organization_id": org_a_id},
    )
    pb = await client.patch(
        f"/api/v1/enterprise/users/{user_b_id}",
        headers=admin_h,
        json={"organization_id": org_b_id},
    )
    assert pa.status_code == 200, pa.text
    assert pb.status_code == 200, pb.text
    headers_a = await _login(client, email_a, password)
    headers_b = await _login(client, email_b, password)

    model_b_name = f"org-b-archived-{_uid()}"
    create_b = await client.post(
        "/api/v1/models",
        headers=headers_b,
        json={"name": model_b_name, "description": "org B archived", "owner": "b-team"},
    )
    assert create_b.status_code == 201, create_b.text
    model_b_id = create_b.json()["id"]
    archived_b = await client.delete(f"/api/v1/models/{model_b_id}", headers=headers_b)
    assert archived_b.status_code == 204, archived_b.text

    listed = await client.get("/api/v1/admin/archived", headers=headers_a)
    assert listed.status_code == 200, listed.text
    model_ids = {row["id"] for row in listed.json()["models"]}
    assert model_b_id not in model_ids


@pytest.mark.integration
async def test_admin_archived_returns_seven_keys(client):
    admin_h = await admin_headers(client)
    r = await client.get("/api/v1/admin/archived", headers=admin_h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body.keys()) == {
        "models",
        "datasets",
        "prompts",
        "applications",
        "tools",
        "artifacts",
        "modules",
    }
    for key in body:
        assert isinstance(body[key], list)


@pytest.mark.integration
async def test_editor_and_viewer_forbidden(client):
    admin_h = await admin_headers(client)
    _, _, editor_h = await _register_role(client, admin_h, "editor")
    _, _, viewer_h = await _register_role(client, admin_h, "viewer")

    editor_resp = await client.get("/api/v1/admin/archived", headers=editor_h)
    viewer_resp = await client.get("/api/v1/admin/archived", headers=viewer_h)
    assert editor_resp.status_code == 403, editor_resp.text
    assert viewer_resp.status_code == 403, viewer_resp.text


@pytest.mark.parametrize(
    "route_key,route_path",
    [
        ("models", "/api/v1/models"),
        ("datasets", "/api/v1/datasets"),
        ("prompts", "/api/v1/prompts"),
        ("applications", "/api/v1/applications"),
        ("tools", "/api/v1/tools"),
        ("artifacts", "/api/v1/artifacts"),
        ("modules", "/api/v1/modules"),
    ],
)
@pytest.mark.integration
async def test_only_archived_assets_appear(client, route_key, route_path):
    admin_h = await admin_headers(client)
    suffix = _uid()
    create_body = ARCHIVE_CREATE[route_key](suffix)
    created = await client.post(route_path, headers=admin_h, json=create_body)
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]

    before = await client.get("/api/v1/admin/archived", headers=admin_h)
    assert before.status_code == 200, before.text
    before_ids = {row["id"] for row in before.json()[route_key]}
    assert asset_id not in before_ids

    archived = await client.delete(f"{route_path}/{asset_id}", headers=admin_h)
    assert archived.status_code == 204, archived.text

    after = await client.get("/api/v1/admin/archived", headers=admin_h)
    assert after.status_code == 200, after.text
    after_ids = {row["id"] for row in after.json()[route_key]}
    assert asset_id in after_ids


@pytest.mark.integration
async def test_restore_removes_asset_from_archived_list(client):
    admin_h = await admin_headers(client)
    suffix = _uid()
    created = await client.post(
        "/api/v1/models",
        headers=admin_h,
        json=ARCHIVE_CREATE["models"](suffix),
    )
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]

    archived = await client.delete(f"/api/v1/models/{asset_id}", headers=admin_h)
    assert archived.status_code == 204, archived.text

    listed = await client.get("/api/v1/admin/archived", headers=admin_h)
    assert asset_id in {row["id"] for row in listed.json()["models"]}

    restored = await client.post(f"/api/v1/models/{asset_id}/restore", headers=admin_h)
    assert restored.status_code == 200, restored.text

    listed_after = await client.get("/api/v1/admin/archived", headers=admin_h)
    assert asset_id not in {row["id"] for row in listed_after.json()["models"]}
