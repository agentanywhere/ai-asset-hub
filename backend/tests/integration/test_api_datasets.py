"""Datasets API."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_datasets_list_requires_auth(client):
    r = await client.get("/api/v1/datasets")
    assert r.status_code == 401


@pytest.mark.integration
async def test_datasets_list(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/datasets", headers=h)
    assert r.status_code == 200
    data = r.json()
    items = data["items"] if isinstance(data, dict) else data
    assert isinstance(items, list)


@pytest.mark.integration
async def test_datasets_create_get_version(client):
    h = await admin_headers(client)
    name = f"it-dataset-{uuid.uuid4().hex[:8]}"
    create = await client.post(
        "/api/v1/datasets",
        json={
            "name": name,
            "description": "integration test dataset",
            "owner": "qa",
            "tags": ["integration"],
            "initial_version": {
                "version": "0.1.0",
                "type": "tabular",
                "format": "csv",
                "storage_path": "s3://test/path",
            },
        },
        headers=h,
    )
    assert create.status_code == 201, create.text
    body = create.json()
    assert body["name"] == name
    ds_id = body["id"]

    get_r = await client.get(f"/api/v1/datasets/{ds_id}", headers=h)
    assert get_r.status_code == 200
    got = get_r.json()
    assert got["name"] == name
    assert any(v.get("version") == "0.1.0" for v in got.get("versions") or [])

    ver = await client.post(
        f"/api/v1/datasets/{ds_id}/versions",
        json={"version": "0.2.0", "type": "tabular", "format": "parquet"},
        headers=h,
    )
    assert ver.status_code == 201, ver.text
    assert ver.json()["version"] == "0.2.0"
