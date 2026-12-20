"""Artifacts API (metadata only in integration; upload needs MinIO)."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_artifacts_list_requires_auth(client):
    r = await client.get("/api/v1/artifacts")
    assert r.status_code == 401


@pytest.mark.integration
async def test_artifacts_create_and_get(client):
    h = await admin_headers(client)
    name = f"it-artifact-{uuid.uuid4().hex[:8]}"
    create = await client.post(
        "/api/v1/artifacts",
        json={
            "name": name,
            "description": "integration artifact",
            "owner": "qa",
            "type": "weights",
            "tags": ["integration"],
        },
        headers=h,
    )
    assert create.status_code == 201, create.text
    aid = create.json()["id"]

    get_r = await client.get(f"/api/v1/artifacts/{aid}", headers=h)
    assert get_r.status_code == 200
    assert get_r.json()["name"] == name


@pytest.mark.integration
async def test_artifacts_download_url_without_file_404(client):
    h = await admin_headers(client)
    name = f"it-artifact-nofile-{uuid.uuid4().hex[:8]}"
    create = await client.post(
        "/api/v1/artifacts",
        json={"name": name, "owner": "qa", "type": "blob"},
        headers=h,
    )
    assert create.status_code == 201
    aid = create.json()["id"]
    r = await client.get(f"/api/v1/artifacts/{aid}/download-url", headers=h)
    assert r.status_code == 404
