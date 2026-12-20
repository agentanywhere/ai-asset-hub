"""Integration tests: content_kind facet on /api/v1/search.

Filtering by content_kind=none returns only models whose versions all have
content_kind 'none' (or which have no versions at all). A model whose version
was upgraded to a concrete content_kind is excluded.

Run with:
    DATABASE_URL=... pytest backend/tests/integration/test_search_content_kind_facet.py -v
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


async def test_content_kind_none_facet_returns_versionless_models(client):
    """A model version with default content_kind='none' appears in the content_kind=none facet."""
    headers = await _login(client)
    unique_name = f"ck-none-{_uid()}"

    r_create = await client.post(
        "/api/v1/models",
        json={"name": unique_name, "description": "content-kind facet test"},
        headers=headers,
    )
    assert r_create.status_code == 201, r_create.text
    asset_id = r_create.json()["id"]

    # Add a version; versions default to content_kind='none' until content is attached.
    r_ver = await client.post(
        f"/api/v1/models/{asset_id}/versions",
        json={"version": f"v{_uid()}"},
        headers=headers,
    )
    assert r_ver.status_code == 201, r_ver.text
    assert r_ver.json().get("content_kind") == "none"

    r_search = await client.get(
        f"/api/v1/search?q={unique_name}&asset_type=model&content_kind=none",
        headers=headers,
    )
    assert r_search.status_code == 200, r_search.text
    ids = [item["id"] for item in r_search.json()]
    assert asset_id in ids, (
        "Model whose version has content_kind=none should appear under content_kind=none facet"
    )


async def test_content_kind_facet_search_returns_200(client):
    """The content_kind query parameter is accepted without error."""
    headers = await _login(client)
    r = await client.get(
        "/api/v1/search?asset_type=model&content_kind=uploaded",
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)
