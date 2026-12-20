"""Version and lifecycle parity integration tests for all seven asset types.

Tests create version → promote → forbidden transition → delete draft/published.
Modules retain their bespoke version collection routes, while factory item routes
enforce the module approval gate.

Run with:
    DATABASE_URL=... pytest backend/tests/integration/test_version_lifecycle_parity.py -v
"""
from __future__ import annotations

import uuid

import pytest


pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _uid() -> str:
    return uuid.uuid4().hex[:8]


async def _login(client) -> dict[str, str]:
    from app.core.config import settings
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------------------------------------------------------------------------
# Per-type configuration
# ---------------------------------------------------------------------------

VERSION_CONFIGS = [
    pytest.param(
        {
            "route": "/api/v1/models",
            "create_asset": lambda s: {"name": f"model-{s}", "description": "lifecycle test"},
            "create_version": lambda v: {"version": v, "framework": "pytorch"},
        },
        id="model",
    ),
    pytest.param(
        {
            "route": "/api/v1/datasets",
            "create_asset": lambda s: {"name": f"dataset-{s}", "description": "lifecycle test"},
            "create_version": lambda v: {"version": v},
        },
        id="dataset",
    ),
    pytest.param(
        {
            "route": "/api/v1/prompts",
            "create_asset": lambda s: {"name": f"prompt-{s}", "description": "lifecycle test"},
            "create_version": lambda v: {"version": v, "template": "Hello {{ name }}"},
        },
        id="prompt",
    ),
    pytest.param(
        {
            "route": "/api/v1/applications",
            "create_asset": lambda s: {"name": f"application-{s}", "description": "lifecycle test"},
            "create_version": lambda v: {"version": v},
        },
        id="application",
    ),
    pytest.param(
        {
            "route": "/api/v1/tools",
            "create_asset": lambda s: {"name": f"tool-{s}", "description": "lifecycle test"},
            "create_version": lambda v: {"version": v},
        },
        id="tool",
    ),
    pytest.param(
        {
            "route": "/api/v1/artifacts",
            "create_asset": lambda s: {"name": f"artifact-{s}", "description": "lifecycle test"},
            "create_version": lambda v: {"version": v},
        },
        id="artifact",
    ),
    pytest.param(
        {
            "route": "/api/v1/modules",
            "create_asset": lambda s: {"name": f"module-{s}", "description": "lifecycle test"},
            "create_version": lambda v: {"version": v},
            "approval_gated": True,
        },
        id="module",
    ),
]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

async def _make_asset(client, headers, cfg):
    suffix = _uid()
    r = await client.post(cfg["route"], json=cfg["create_asset"](suffix), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _make_version(client, headers, cfg, asset_id, ver_str=None):
    ver_str = ver_str or f"v{_uid()}"
    r = await client.post(
        f"{cfg['route']}/{asset_id}/versions",
        json=cfg["create_version"](ver_str),
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _allow_publish(cfg, version_id):
    if not cfg.get("approval_gated"):
        return
    from app.core.database import AsyncSessionLocal
    from app.models.module_hub import ModuleVersion

    async with AsyncSessionLocal() as db:
        version = await db.get(ModuleVersion, version_id)
        assert version is not None
        version.publish_status = "approved"
        await db.commit()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cfg", VERSION_CONFIGS)
async def test_create_version_returns_draft(client, cfg):
    headers = await _login(client)
    asset_id = await _make_asset(client, headers, cfg)
    ver = await _make_version(client, headers, cfg, asset_id)
    assert ver["lifecycle_status"] == "draft"


@pytest.mark.parametrize("cfg", VERSION_CONFIGS)
async def test_duplicate_version_string_returns_400(client, cfg):
    headers = await _login(client)
    asset_id = await _make_asset(client, headers, cfg)
    ver_str = f"v{_uid()}"
    await _make_version(client, headers, cfg, asset_id, ver_str)

    r2 = await client.post(
        f"{cfg['route']}/{asset_id}/versions",
        json=cfg["create_version"](ver_str),
        headers=headers,
    )
    assert r2.status_code == 400, r2.text


@pytest.mark.parametrize("cfg", VERSION_CONFIGS)
async def test_get_version_returns_detail(client, cfg):
    headers = await _login(client)
    asset_id = await _make_asset(client, headers, cfg)
    ver = await _make_version(client, headers, cfg, asset_id)

    r = await client.get(
        f"{cfg['route']}/{asset_id}/versions/{ver['id']}", headers=headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["id"] == ver["id"]


@pytest.mark.parametrize("cfg", VERSION_CONFIGS)
async def test_promote_draft_to_published(client, cfg):
    headers = await _login(client)
    asset_id = await _make_asset(client, headers, cfg)
    ver = await _make_version(client, headers, cfg, asset_id)
    ver_id = ver["id"]
    await _allow_publish(cfg, ver_id)

    r = await client.post(
        f"{cfg['route']}/{asset_id}/versions/{ver_id}/lifecycle",
        json={"status": "published"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["lifecycle_status"] == "published"


@pytest.mark.parametrize("cfg", VERSION_CONFIGS)
async def test_forbidden_lifecycle_transition_returns_409(client, cfg):
    """draft → retired is not a permitted transition."""
    headers = await _login(client)
    asset_id = await _make_asset(client, headers, cfg)
    ver = await _make_version(client, headers, cfg, asset_id)
    ver_id = ver["id"]

    r = await client.post(
        f"{cfg['route']}/{asset_id}/versions/{ver_id}/lifecycle",
        json={"status": "retired"},
        headers=headers,
    )
    assert r.status_code == 409, r.text
    detail = r.json().get("detail", {})
    if isinstance(detail, dict):
        assert detail.get("code") == "lifecycle.forbidden"


@pytest.mark.parametrize("cfg", VERSION_CONFIGS)
async def test_delete_draft_version_returns_204(client, cfg):
    headers = await _login(client)
    asset_id = await _make_asset(client, headers, cfg)
    ver = await _make_version(client, headers, cfg, asset_id)
    ver_id = ver["id"]

    r = await client.delete(
        f"{cfg['route']}/{asset_id}/versions/{ver_id}", headers=headers
    )
    assert r.status_code == 204, r.text


@pytest.mark.parametrize("cfg", VERSION_CONFIGS)
async def test_delete_published_version_returns_409(client, cfg):
    """Published versions are immutable; deletion must be refused."""
    headers = await _login(client)
    asset_id = await _make_asset(client, headers, cfg)
    ver = await _make_version(client, headers, cfg, asset_id)
    ver_id = ver["id"]

    # Promote to published first.
    await _allow_publish(cfg, ver_id)
    r_promote = await client.post(
        f"{cfg['route']}/{asset_id}/versions/{ver_id}/lifecycle",
        json={"status": "published"},
        headers=headers,
    )
    assert r_promote.status_code == 200, r_promote.text

    r_del = await client.delete(
        f"{cfg['route']}/{asset_id}/versions/{ver_id}", headers=headers
    )
    assert r_del.status_code == 409, r_del.text
    detail = r_del.json().get("detail", {})
    if isinstance(detail, dict):
        assert detail.get("code") == "version.not_draft"
