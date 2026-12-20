"""RBAC: viewer cannot mutate; analytics admin-only."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_viewer_cannot_create_model(client):
    admin_h = await admin_headers(client)
    email = f"viewer-only-{uuid.uuid4().hex[:8]}@example.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "pw-test-12345", "role": "viewer"},
        headers=admin_h,
    )
    assert reg.status_code == 201, reg.text

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "pw-test-12345"},
    )
    assert login.status_code == 200
    vh = {"Authorization": f"Bearer {login.json()['access_token']}"}

    r = await client.post(
        "/api/v1/models",
        json={"name": f"should-fail-{uuid.uuid4().hex[:8]}", "owner": "qa"},
        headers=vh,
    )
    assert r.status_code == 403


@pytest.mark.integration
async def test_viewer_cannot_access_analytics(client):
    admin_h = await admin_headers(client)
    email = f"viewer-analytics-{uuid.uuid4().hex[:8]}@example.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "pw-test-12345", "role": "viewer"},
        headers=admin_h,
    )
    assert reg.status_code == 201

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "pw-test-12345"},
    )
    vh = {"Authorization": f"Bearer {login.json()['access_token']}"}

    r = await client.get("/api/v1/analytics/events", headers=vh)
    assert r.status_code == 403
