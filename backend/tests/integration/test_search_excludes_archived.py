"""Integration tests: archived assets are excluded from search results.

Run with:
    DATABASE_URL=... pytest backend/tests/integration/test_search_excludes_archived.py -v
"""
from __future__ import annotations

import uuid

import pytest


pytestmark = pytest.mark.integration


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


async def test_archived_model_absent_from_search(client):
    """Archive a model then confirm /api/v1/search does not return it."""
    headers = await _login(client)
    unique_name = f"sch-arch-{_uid()}"

    r_create = await client.post(
        "/api/v1/models",
        json={"name": unique_name, "description": "search-excludes-archived"},
        headers=headers,
    )
    assert r_create.status_code == 201
    asset_id = r_create.json()["id"]

    r_del = await client.delete(f"/api/v1/models/{asset_id}", headers=headers)
    assert r_del.status_code == 204

    r_search = await client.get(
        f"/api/v1/search?q={unique_name}&asset_type=model", headers=headers
    )
    assert r_search.status_code == 200
    ids = [item["id"] for item in r_search.json()]
    assert asset_id not in ids, (
        "Archived model must not appear in search results"
    )


async def test_active_model_appears_in_search(client):
    """A live model is discoverable by name search."""
    headers = await _login(client)
    unique_name = f"sch-live-{_uid()}"

    r_create = await client.post(
        "/api/v1/models",
        json={"name": unique_name, "description": "live model for search test"},
        headers=headers,
    )
    assert r_create.status_code == 201
    asset_id = r_create.json()["id"]

    r_search = await client.get(
        f"/api/v1/search?q={unique_name}&asset_type=model", headers=headers
    )
    assert r_search.status_code == 200
    ids = [item["id"] for item in r_search.json()]
    assert asset_id in ids, "Active model must appear in search results"


async def test_archived_then_restored_reappears_in_search(client):
    """Restore an archived model and confirm it returns in search."""
    headers = await _login(client)
    unique_name = f"sch-restore-{_uid()}"

    r_create = await client.post(
        "/api/v1/models",
        json={"name": unique_name, "description": "restore search test"},
        headers=headers,
    )
    assert r_create.status_code == 201
    asset_id = r_create.json()["id"]

    await client.delete(f"/api/v1/models/{asset_id}", headers=headers)
    await client.post(f"/api/v1/models/{asset_id}/restore", headers=headers)

    r_search = await client.get(
        f"/api/v1/search?q={unique_name}&asset_type=model", headers=headers
    )
    assert r_search.status_code == 200
    ids = [item["id"] for item in r_search.json()]
    assert asset_id in ids, "Restored model must reappear in search"
