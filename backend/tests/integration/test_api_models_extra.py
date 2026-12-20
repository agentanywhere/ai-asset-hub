"""Additional models API coverage (versions)."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_model_add_version(client):
    h = await admin_headers(client)
    name = f"it-model-ver-{uuid.uuid4().hex[:8]}"
    create = await client.post(
        "/api/v1/models",
        json={"name": name, "owner": "qa", "tags": ["integration"]},
        headers=h,
    )
    assert create.status_code == 201, create.text
    mid = create.json()["id"]

    v = await client.post(
        f"/api/v1/models/{mid}/versions",
        json={"version": "2.0.0", "framework": "pytorch", "task": "classification"},
        headers=h,
    )
    assert v.status_code == 201, v.text
    assert v.json()["version"] == "2.0.0"
    assert v.json()["model_id"] == mid


@pytest.mark.integration
async def test_model_version_unknown_model_404(client):
    h = await admin_headers(client)
    r = await client.post(
        f"/api/v1/models/{uuid.uuid4()}/versions",
        json={"version": "1.0.0"},
        headers=h,
    )
    assert r.status_code == 404
