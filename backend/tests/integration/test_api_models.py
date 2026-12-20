"""Integration tests for models API (list, create, get)."""
import uuid

import pytest
from app.core.config import settings


@pytest.mark.integration
async def test_models_list_requires_auth(client):
    r = await client.get("/api/v1/models")
    assert r.status_code == 401


@pytest.mark.integration
async def test_models_list(client):
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    r = await client.get("/api/v1/models", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    # Factory returns Page envelope; accept both envelope and raw list for compat.
    items = data["items"] if isinstance(data, dict) else data
    assert isinstance(items, list)


@pytest.mark.integration
async def test_models_create_and_get(client):
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    name = f"test-model-integration-{uuid.uuid4().hex[:10]}"
    create = await client.post(
        "/api/v1/models",
        json={
            "name": name,
            "description": "Created by integration test",
            "owner": "test",
            "tags": ["test"],
        },
        headers=headers,
    )
    assert create.status_code == 201
    body = create.json()
    assert body["name"] == name
    model_id = body["id"]
    get_r = await client.get(f"/api/v1/models/{model_id}", headers=headers)
    assert get_r.status_code == 200
    assert get_r.json()["name"] == name
