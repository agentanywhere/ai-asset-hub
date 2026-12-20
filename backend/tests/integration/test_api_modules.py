"""Internal modules hub API."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_modules_list_requires_auth(client):
    r = await client.get("/api/v1/modules")
    assert r.status_code == 401


@pytest.mark.integration
async def test_modules_list_and_create_get(client):
    h = await admin_headers(client)
    listed = await client.get("/api/v1/modules?limit=5", headers=h)
    assert listed.status_code == 200
    data = listed.json()
    lst = data["items"] if isinstance(data, dict) else data
    assert isinstance(lst, list)

    name = f"it-module-{uuid.uuid4().hex[:8]}"
    create = await client.post(
        "/api/v1/modules",
        json={
            "name": name,
            "description": "integration module",
            "owner": "qa",
            "tags": ["integration"],
            "org_scope": "org-a",
            "project_scope": "proj-1",
            "visibility": "private",
        },
        headers=h,
    )
    assert create.status_code == 201, create.text
    mid = create.json()["id"]

    one = await client.get(f"/api/v1/modules/{mid}", headers=h)
    assert one.status_code == 200
    assert one.json()["name"] == name


@pytest.mark.integration
async def test_modules_pending_requires_admin(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/modules/approvals/pending", headers=h)
    assert r.status_code == 200
    data = r.json()
    lst = data["items"] if isinstance(data, dict) else data
    assert isinstance(lst, list)


@pytest.mark.integration
async def test_modules_search_query_param(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/modules?q=it-module&limit=10", headers=h)
    assert r.status_code == 200
    data = r.json()
    lst = data["items"] if isinstance(data, dict) else data
    assert isinstance(lst, list)
