"""Saved searches API."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_saved_searches_requires_auth(client):
    r = await client.get("/api/v1/saved-searches")
    assert r.status_code == 401


@pytest.mark.integration
async def test_saved_searches_crud(client):
    h = await admin_headers(client)
    suffix = uuid.uuid4().hex[:8]
    create = await client.post(
        "/api/v1/saved-searches",
        json={
            "name": f"my-search-{suffix}",
            "params": {"q": "test", "asset_type": "model", "tag": "integration"},
        },
        headers=h,
    )
    assert create.status_code == 201, create.text
    row = create.json()
    sid = row["id"]
    assert row["name"] == f"my-search-{suffix}"
    assert row["params"]["q"] == "test"

    listed = await client.get("/api/v1/saved-searches", headers=h)
    assert listed.status_code == 200
    ids = {x["id"] for x in listed.json()}
    assert sid in ids

    one = await client.get(f"/api/v1/saved-searches/{sid}", headers=h)
    assert one.status_code == 200

    deleted = await client.delete(f"/api/v1/saved-searches/{sid}", headers=h)
    assert deleted.status_code == 204

    missing = await client.get(f"/api/v1/saved-searches/{sid}", headers=h)
    assert missing.status_code == 404


@pytest.mark.integration
async def test_saved_search_delete_unknown_404(client):
    h = await admin_headers(client)
    r = await client.delete(f"/api/v1/saved-searches/{uuid.uuid4()}", headers=h)
    assert r.status_code == 404
