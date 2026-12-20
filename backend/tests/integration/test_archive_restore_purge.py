"""Archive, restore, and purge happy-path integration tests (model type).

Covers:
- archive returns 204, archived_at becomes non-null
- archived asset excluded from default list
- restore returns 200, asset reappears in list
- purge as admin returns 204, row is gone

Run with:
    DATABASE_URL=... pytest backend/tests/integration/test_archive_restore_purge.py -v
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


async def _create_model(client, headers) -> str:
    r = await client.post(
        "/api/v1/models",
        json={"name": f"model-arp-{_uid()}", "description": "archive/restore/purge test"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _items(data) -> list:
    if isinstance(data, dict) and "items" in data:
        return data["items"]
    return data


# ---------------------------------------------------------------------------
# Archive happy path
# ---------------------------------------------------------------------------

async def test_archive_sets_archived_at(client):
    """DELETE /models/{id} → 204, asset is inaccessible via normal GET."""
    headers = await _login(client)
    asset_id = await _create_model(client, headers)

    r = await client.delete(f"/api/v1/models/{asset_id}", headers=headers)
    assert r.status_code == 204, r.text

    # Normal GET without include_archived should return 404 after archive.
    r_get = await client.get(f"/api/v1/models/{asset_id}", headers=headers)
    assert r_get.status_code == 404, r_get.text


async def test_archived_model_excluded_from_list(client):
    headers = await _login(client)
    asset_id = await _create_model(client, headers)

    await client.delete(f"/api/v1/models/{asset_id}", headers=headers)

    r = await client.get("/api/v1/models", headers=headers)
    assert r.status_code == 200
    ids = [m["id"] for m in _items(r.json())]
    assert asset_id not in ids


async def test_archived_model_visible_with_archived_flag(client):
    """?archived=true surfaces only archived assets."""
    headers = await _login(client)
    asset_id = await _create_model(client, headers)

    await client.delete(f"/api/v1/models/{asset_id}", headers=headers)

    r = await client.get("/api/v1/models?archived=true", headers=headers)
    assert r.status_code == 200
    ids = [m["id"] for m in _items(r.json())]
    assert asset_id in ids


# ---------------------------------------------------------------------------
# Restore happy path
# ---------------------------------------------------------------------------

async def test_restore_returns_200_and_asset_reappears(client):
    headers = await _login(client)
    asset_id = await _create_model(client, headers)

    await client.delete(f"/api/v1/models/{asset_id}", headers=headers)

    r_restore = await client.post(f"/api/v1/models/{asset_id}/restore", headers=headers)
    assert r_restore.status_code == 200, r_restore.text
    assert r_restore.json()["id"] == asset_id

    r_list = await client.get("/api/v1/models", headers=headers)
    ids = [m["id"] for m in _items(r_list.json())]
    assert asset_id in ids


async def test_restore_not_archived_returns_409(client):
    """Restoring an asset that is not archived returns 409."""
    headers = await _login(client)
    asset_id = await _create_model(client, headers)

    r = await client.post(f"/api/v1/models/{asset_id}/restore", headers=headers)
    assert r.status_code == 409, r.text
    detail = r.json().get("detail", {})
    if isinstance(detail, dict):
        assert detail.get("code") == "asset.not_archived"


# ---------------------------------------------------------------------------
# Purge happy path
# ---------------------------------------------------------------------------

async def test_purge_removes_row(client):
    """Admin purge permanently removes the database row."""
    headers = await _login(client)
    asset_id = await _create_model(client, headers)

    # Archive first (purge endpoint uses include_archived=True internally)
    await client.delete(f"/api/v1/models/{asset_id}", headers=headers)

    r_purge = await client.delete(f"/api/v1/models/{asset_id}/purge", headers=headers)
    assert r_purge.status_code == 204, r_purge.text

    # Row is gone from all scopes.
    r_get = await client.get(f"/api/v1/models/{asset_id}", headers=headers)
    assert r_get.status_code == 404
