"""Exercise asset-router factory list filters and validation branches (live API)."""
from __future__ import annotations

import uuid

import pytest

from tests.integration.helpers import admin_headers


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_models_list_invalid_sort_and_order(client):
    headers = await admin_headers(client)
    bad_sort = await client.get("/api/v1/models", headers=headers, params={"sort": "not_a_field"})
    assert bad_sort.status_code == 400, bad_sort.text
    bad_order = await client.get("/api/v1/models", headers=headers, params={"order": "sideways"})
    assert bad_order.status_code == 400, bad_order.text


@pytest.mark.asyncio
async def test_models_list_filters_and_404(client):
    headers = await admin_headers(client)
    suffix = uuid.uuid4().hex[:8]
    created = await client.post(
        "/api/v1/models",
        headers=headers,
        json={"name": f"router-filter-{suffix}", "description": "factory list", "tags": ["cov", "tier-a"]},
    )
    assert created.status_code == 201, created.text
    model_id = created.json()["id"]

    by_q = await client.get("/api/v1/models", headers=headers, params={"q": f"router-filter-{suffix}"})
    assert by_q.status_code == 200
    assert any(i["id"] == model_id for i in by_q.json().get("items", by_q.json() if isinstance(by_q.json(), list) else []))

    by_tag = await client.get("/api/v1/models", headers=headers, params={"tag": "cov"})
    assert by_tag.status_code == 200

    missing = await client.get(f"/api/v1/models/{uuid.uuid4()}", headers=headers)
    assert missing.status_code == 404

    # archived filter branches
    archived = await client.get("/api/v1/models", headers=headers, params={"archived": "true"})
    assert archived.status_code == 200
    not_archived = await client.get("/api/v1/models", headers=headers, params={"archived": "false"})
    assert not_archived.status_code == 200


@pytest.mark.asyncio
async def test_models_content_verify_broken_artifact_ref(client):
    """API-level verify must report failure for a missing artifact_ref target."""
    headers = await admin_headers(client)
    suffix = uuid.uuid4().hex[:8]
    created = await client.post(
        "/api/v1/models",
        headers=headers,
        json={"name": f"verify-ref-{suffix}", "description": "broken ref"},
    )
    assert created.status_code == 201, created.text
    model_id = created.json()["id"]
    ver = await client.post(
        f"/api/v1/models/{model_id}/versions",
        headers=headers,
        json={"version": "1.0.0", "framework": "pytorch"},
    )
    assert ver.status_code == 201, ver.text
    version_id = ver.json()["id"]

    # Attach a non-existent artifact id via content endpoint when available.
    attach = await client.post(
        f"/api/v1/models/{model_id}/versions/{version_id}/content/artifact-ref",
        headers=headers,
        json={"artifact_id": f"art-missing-{suffix}"},
    )
    # Missing artifact must be refused at attach, or attach then fail verify.
    if attach.status_code in {200, 201}:
        verify = await client.post(
            f"/api/v1/models/{model_id}/versions/{version_id}/content/verify",
            headers=headers,
        )
        assert verify.status_code == 200, verify.text
        assert verify.json().get("ok") is False
    else:
        assert attach.status_code in {400, 404, 409, 422}, attach.text
