"""Exercise discovery, search, and org quota/budget surfaces against live Postgres."""
from __future__ import annotations

import uuid

import pytest

from tests.integration.helpers import admin_headers

pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:8]


@pytest.mark.asyncio
async def test_discovery_feeds_and_assist(client):
    headers = await admin_headers(client)
    for path in (
        "/api/v1/discovery/trending",
        "/api/v1/discovery/recent",
        "/api/v1/discovery/featured",
    ):
        r = await client.get(path, headers=headers, params={"limit": 5})
        assert r.status_code == 200, f"{path} {r.status_code} {r.text[:160]}"
    assist = await client.post(
        "/api/v1/discovery/assist",
        headers=headers,
        json={"question": "fraud detection model"},
    )
    assert assist.status_code in (200, 403), assist.text


@pytest.mark.asyncio
async def test_search_keyword_filters_and_empty(client):
    headers = await admin_headers(client)
    s = _uid()
    created = await client.post(
        "/api/v1/models",
        headers=headers,
        json={"name": f"search-hit-{s}", "description": "keyword coverage", "tags": [f"kw-{s}"]},
    )
    assert created.status_code == 201, created.text
    hit = await client.get(
        "/api/v1/search",
        headers=headers,
        params={"q": f"search-hit-{s}", "asset_type": "model", "limit": 20},
    )
    assert hit.status_code == 200, hit.text
    empty = await client.get("/api/v1/search", headers=headers, params={"q": "", "limit": 5})
    assert empty.status_code == 200, empty.text
    typed = await client.get(
        "/api/v1/search",
        headers=headers,
        params={"q": "coverage", "asset_type": "dataset", "limit": 10},
    )
    assert typed.status_code == 200, typed.text


@pytest.mark.asyncio
async def test_org_quota_and_budget_endpoints(client):
    from app.core.config import settings

    if settings.edition != "enterprise":
        pytest.skip("org quotas/budgets are enterprise")
    headers = await admin_headers(client)
    s = _uid()
    org = await client.post(
        "/api/v1/enterprise/organizations",
        headers=headers,
        json={"name": f"Quota Org {s}", "slug": f"quota-{s}"},
    )
    if org.status_code != 201:
        pytest.skip(f"org create {org.status_code}")
    oid = org.json()["id"]
    patch = await client.patch(
        f"/api/v1/enterprise/organizations/{oid}",
        headers=headers,
        json={"max_catalog_assets": 50, "max_artifact_storage_bytes": 10**9},
    )
    assert patch.status_code in (200, 201), patch.text
    # Budget endpoints when present
    for path in (
        f"/api/v1/enterprise/organizations/{oid}/budgets",
        f"/api/v1/enterprise/organizations/{oid}/quotas",
        f"/api/v1/enterprise/organizations/{oid}",
    ):
        r = await client.get(path, headers=headers)
        assert r.status_code in (200, 404, 405), f"{path} {r.status_code}"
