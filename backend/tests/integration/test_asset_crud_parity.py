"""Parameterised CRUD-parity integration tests for catalogue asset types.

Covers all seven asset types: create (201), list envelope, pagination, get, patch,
archive (DELETE 204), archived exclusion, archive-twice (409), restore (200),
duplicate-name validation, and purge as admin (204).

Run with:
    DATABASE_URL=... pytest backend/tests/integration/test_asset_crud_parity.py -v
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


def _items(data) -> list:
    """Unwrap envelope or return raw list."""
    if isinstance(data, dict) and "items" in data:
        return data["items"]
    return data


# ---------------------------------------------------------------------------
# Asset-type configurations
# ---------------------------------------------------------------------------

ASSET_CONFIGS = [
    pytest.param(
        {
            "route": "/api/v1/models",
            "create": lambda s: {"name": f"model-{s}", "description": "parity test"},
            "id_field": "id",
        },
        id="model",
    ),
    pytest.param(
        {
            "route": "/api/v1/datasets",
            "create": lambda s: {"name": f"dataset-{s}", "description": "parity test"},
            "id_field": "id",
        },
        id="dataset",
    ),
    pytest.param(
        {
            "route": "/api/v1/prompts",
            "create": lambda s: {"name": f"prompt-{s}", "description": "parity test"},
            "id_field": "id",
        },
        id="prompt",
    ),
    pytest.param(
        {
            "route": "/api/v1/applications",
            "create": lambda s: {"name": f"app-{s}", "description": "parity test"},
            "id_field": "id",
        },
        id="application",
    ),
    pytest.param(
        {
            "route": "/api/v1/tools",
            "create": lambda s: {"name": f"tool-{s}", "description": "parity test"},
            "id_field": "id",
        },
        id="tool",
    ),
    pytest.param(
        {
            "route": "/api/v1/artifacts",
            "create": lambda s: {"name": f"artifact-{s}", "description": "parity test"},
            "id_field": "id",
        },
        id="artifact",
    ),
    # Modules: use_catalog_access_predicate=False, no approval_status column.
    # Included here so any regression in factory wiring surfaces immediately.
    pytest.param(
        {
            "route": "/api/v1/modules",
            "create": lambda s: {"name": f"module-{s}", "description": "parity test"},
            "id_field": "id",
        },
        id="module",
    ),
]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_create_returns_201(client, cfg):
    headers = await _login(client)
    suffix = _uid()
    r = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert cfg["id_field"] in body
    assert body["name"].endswith(suffix)


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_list_returns_envelope(client, cfg):
    headers = await _login(client)
    r = await client.get(cfg["route"], headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert isinstance(data, dict), "Expected envelope dict"
    assert "items" in data
    assert "total" in data
    assert "skip" in data
    assert "limit" in data
    assert isinstance(data["items"], list)


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_pagination_skip_limit(client, cfg):
    """skip=0&limit=1 returns at most one item; total reflects all assets."""
    headers = await _login(client)
    # Ensure at least one asset exists.
    await client.post(cfg["route"], json=cfg["create"](_uid()), headers=headers)

    r = await client.get(f"{cfg['route']}?skip=0&limit=1", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data["items"]) <= 1
    assert data["limit"] == 1
    assert data["total"] >= 1

    r2 = await client.get(f"{cfg['route']}?skip=999&limit=10", headers=headers)
    assert r2.status_code == 200, r2.text
    assert isinstance(r2.json()["items"], list)


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_get_returns_asset(client, cfg):
    headers = await _login(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201
    asset_id = created.json()[cfg["id_field"]]

    r = await client.get(f"{cfg['route']}/{asset_id}", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()[cfg["id_field"]] == asset_id


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_patch_updates_asset(client, cfg):
    headers = await _login(client)
    created = await client.post(
        cfg["route"], json=cfg["create"](_uid()), headers=headers
    )
    assert created.status_code == 201, created.text
    asset_id = created.json()[cfg["id_field"]]
    renamed = f"renamed-{_uid()}"

    r = await client.patch(
        f"{cfg['route']}/{asset_id}",
        json={"name": renamed, "description": "updated by parity suite"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["name"] == renamed
    assert r.json()["description"] == "updated by parity suite"

    reread = await client.get(f"{cfg['route']}/{asset_id}", headers=headers)
    assert reread.status_code == 200, reread.text
    assert reread.json()["name"] == renamed


async def test_model_rename_duplicate_returns_400_with_code(client):
    headers = await _login(client)
    first = await client.post(
        "/api/v1/models",
        json={"name": f"model-{_uid()}"},
        headers=headers,
    )
    second = await client.post(
        "/api/v1/models",
        json={"name": f"model-{_uid()}"},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    response = await client.patch(
        f"/api/v1/models/{second.json()['id']}",
        json={"name": first.json()["name"]},
        headers=headers,
    )

    assert response.status_code == 400, response.text
    detail = response.json().get("detail", {})
    assert isinstance(detail, dict)
    assert detail.get("code") == "asset.name_taken"
    assert detail.get("field") == "name"


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_archive_returns_204(client, cfg):
    headers = await _login(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201
    asset_id = created.json()[cfg["id_field"]]

    r = await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)
    assert r.status_code == 204, r.text


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_archive_twice_returns_409(client, cfg):
    headers = await _login(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201
    asset_id = created.json()[cfg["id_field"]]

    r1 = await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)
    assert r1.status_code == 204, r1.text

    r2 = await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)
    assert r2.status_code == 409, r2.text
    detail = r2.json().get("detail", {})
    if isinstance(detail, dict):
        assert detail.get("code") == "asset.already_archived"


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_list_excludes_archived(client, cfg):
    headers = await _login(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201
    asset_id = created.json()[cfg["id_field"]]

    await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)

    r = await client.get(cfg["route"], headers=headers)
    assert r.status_code == 200
    ids = [item[cfg["id_field"]] for item in _items(r.json())]
    assert asset_id not in ids, "Archived asset must not appear in default list"


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_restore_makes_visible_again(client, cfg):
    headers = await _login(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201
    asset_id = created.json()[cfg["id_field"]]

    await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)
    r_restore = await client.post(f"{cfg['route']}/{asset_id}/restore", headers=headers)
    assert r_restore.status_code == 200, r_restore.text

    r = await client.get(cfg["route"], headers=headers)
    ids = [item[cfg["id_field"]] for item in _items(r.json())]
    assert asset_id in ids, "Restored asset should appear in default list"


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_duplicate_name_returns_400_with_code(client, cfg):
    headers = await _login(client)
    suffix = _uid()
    body = cfg["create"](suffix)
    r1 = await client.post(cfg["route"], json=body, headers=headers)
    assert r1.status_code == 201

    r2 = await client.post(cfg["route"], json=body, headers=headers)
    assert r2.status_code == 400, r2.text
    detail = r2.json().get("detail", {})
    if isinstance(detail, dict):
        assert detail.get("code") == "asset.name_taken", (
            f"Expected code asset.name_taken, got: {detail}"
        )


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_purge_as_admin_returns_204(client, cfg):
    """Admin can hard-delete (purge) an asset; the row is gone afterwards."""
    headers = await _login(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201
    asset_id = created.json()[cfg["id_field"]]

    # Must archive first so the asset is accessible by _get_asset(include_archived=True)
    await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)

    r_purge = await client.delete(f"{cfg['route']}/{asset_id}/purge", headers=headers)
    assert r_purge.status_code == 204, r_purge.text

    # Confirm the row is gone.
    r_get = await client.get(f"{cfg['route']}/{asset_id}", headers=headers)
    assert r_get.status_code == 404
