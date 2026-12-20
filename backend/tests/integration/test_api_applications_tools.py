"""Applications and tools CRUD (parity registries)."""
import uuid

import pytest
from app.core.config import settings


@pytest.mark.integration
async def test_applications_create_list_get(client):
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    name = f"app-int-{uuid.uuid4().hex[:10]}"
    c = await client.post(
        "/api/v1/applications",
        json={"name": name, "description": "t", "owner": "t", "tags": ["x"], "status": "production"},
        headers=headers,
    )
    assert c.status_code == 201
    app_id = c.json()["id"]
    lst = await client.get("/api/v1/applications", headers=headers)
    assert lst.status_code == 200
    data = lst.json()
    items = data["items"] if isinstance(data, dict) and "items" in data else data
    assert any(x["id"] == app_id for x in items)
    g = await client.get(f"/api/v1/applications/{app_id}", headers=headers)
    assert g.status_code == 200
    assert g.json()["name"] == name


@pytest.mark.integration
async def test_tools_create_get(client):
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    name = f"tool-int-{uuid.uuid4().hex[:10]}"
    c = await client.post(
        "/api/v1/tools",
        json={"name": name, "type": "api", "tags": ["t"], "status": "experimental"},
        headers=headers,
    )
    assert c.status_code == 201
    tid = c.json()["id"]
    g = await client.get(f"/api/v1/tools/{tid}", headers=headers)
    assert g.status_code == 200
    assert g.json()["name"] == name
