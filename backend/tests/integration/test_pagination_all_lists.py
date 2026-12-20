"""Integration tests: all list routes return a pagination envelope and honour skip/limit.

Checks every catalogue list endpoint in the OpenAPI schema for:
- Response is a dict with items/total/skip/limit.
- skip and limit query params are honoured.

Run with:
    DATABASE_URL=... pytest backend/tests/integration/test_pagination_all_lists.py -v
"""
from __future__ import annotations

import pytest


pytestmark = pytest.mark.integration


async def _login(client) -> dict[str, str]:
    from app.core.config import settings
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# Catalogue list endpoints that are expected to return Page envelopes.
CATALOGUE_LIST_ROUTES = [
    "/api/v1/models",
    "/api/v1/datasets",
    "/api/v1/prompts",
    "/api/v1/applications",
    "/api/v1/tools",
    "/api/v1/artifacts",
    "/api/v1/modules",
]


@pytest.mark.parametrize("route", CATALOGUE_LIST_ROUTES)
async def test_list_returns_envelope(client, route):
    headers = await _login(client)
    r = await client.get(route, headers=headers)
    assert r.status_code == 200, f"{route}: {r.text}"
    data = r.json()
    assert isinstance(data, dict), f"{route}: expected dict envelope, got {type(data)}"
    for key in ("items", "total", "skip", "limit"):
        assert key in data, f"{route}: envelope missing key '{key}'"
    assert isinstance(data["items"], list)
    assert isinstance(data["total"], int)
    assert data["total"] >= 0


@pytest.mark.parametrize("route", CATALOGUE_LIST_ROUTES)
async def test_list_honours_limit_one(client, route):
    """limit=1 returns at most one item."""
    headers = await _login(client)
    r = await client.get(f"{route}?limit=1", headers=headers)
    assert r.status_code == 200, f"{route}: {r.text}"
    data = r.json()
    assert len(data["items"]) <= 1
    assert data["limit"] == 1


@pytest.mark.parametrize("route", CATALOGUE_LIST_ROUTES)
async def test_list_honours_skip_beyond_total(client, route):
    """skip=9999 returns an empty items list (not an error)."""
    headers = await _login(client)
    r = await client.get(f"{route}?skip=9999", headers=headers)
    assert r.status_code == 200, f"{route}: {r.text}"
    data = r.json()
    assert data["items"] == [], (
        f"{route}: expected empty items for skip=9999, got {data['items']}"
    )


@pytest.mark.parametrize("route", CATALOGUE_LIST_ROUTES)
async def test_envelope_false_transitional_path(client, route):
    """?envelope=false returns a raw list (transitional backwards-compat path)."""
    headers = await _login(client)
    r = await client.get(f"{route}?envelope=false", headers=headers)
    assert r.status_code == 200, f"{route}: {r.text}"
    data = r.json()
    assert isinstance(data, list), (
        f"{route}: ?envelope=false should return a list, got {type(data)}"
    )
