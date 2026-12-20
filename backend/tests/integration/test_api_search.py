"""Global search API."""
import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_search_requires_auth(client):
    r = await client.get("/api/v1/search")
    assert r.status_code == 401


@pytest.mark.integration
async def test_search_keyword_returns_list(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/search?q=finance", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    if data:
        item = data[0]
        assert "asset_type" in item
        assert "id" in item
        assert "name" in item


@pytest.mark.integration
async def test_search_filter_asset_type_model(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/search?q=model&asset_type=model&limit=20", headers=h)
    assert r.status_code == 200
    for item in r.json():
        assert item["asset_type"] == "model"


@pytest.mark.integration
async def test_search_empty_query_returns_results(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/search?limit=10", headers=h)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.integration
async def test_search_multiword_query_matches_across_hyphenated_name(client):
    import uuid

    h = await admin_headers(client)
    tag = uuid.uuid4().hex[:8]
    name = f"fin{tag}-risk-model"
    r = await client.post("/api/v1/models", json={"name": name, "description": "x"}, headers=h)
    assert r.status_code == 201, r.text
    r = await client.get(f"/api/v1/search?q=risk model fin{tag}&asset_type=model", headers=h)
    assert r.status_code == 200
    assert name in [i["name"] for i in r.json()]


@pytest.mark.integration
async def test_semantic_search_without_api_key_reports_fallback(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "openai_api_key", None)
    h = await admin_headers(client)
    r = await client.get("/api/v1/search?q=threat&semantic=true", headers=h)
    assert r.status_code == 200
    assert r.headers.get("x-semantic-search-fallback") == "not_configured"
    r = await client.get("/api/v1/search?q=threat", headers=h)
    assert "x-semantic-search-fallback" not in r.headers
