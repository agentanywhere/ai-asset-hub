"""Dashboard stats API."""
import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_dashboard_stats_requires_auth(client):
    r = await client.get("/api/v1/dashboard/stats")
    assert r.status_code == 401


@pytest.mark.integration
async def test_dashboard_stats_shape(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/dashboard/stats", headers=h)
    assert r.status_code == 200
    data = r.json()
    for key in ("models", "prompts", "datasets", "applications", "tools", "artifacts", "modules"):
        assert key in data
        assert isinstance(data[key], int)
        assert data[key] >= 0
