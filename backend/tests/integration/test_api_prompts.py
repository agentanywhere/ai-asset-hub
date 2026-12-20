"""Prompts API."""
import uuid

import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_prompts_list_requires_auth(client):
    r = await client.get("/api/v1/prompts")
    assert r.status_code == 401


@pytest.mark.integration
async def test_prompts_create_get_version(client):
    h = await admin_headers(client)
    name = f"it-prompt-{uuid.uuid4().hex[:8]}"
    create = await client.post(
        "/api/v1/prompts",
        json={
            "name": name,
            "description": "integration test",
            "owner": "qa",
            "tags": ["integration"],
            "initial_version": {
                "version": "1.0.0",
                "template": "Hello {{name}}",
                "variables": ["name"],
            },
        },
        headers=h,
    )
    assert create.status_code == 201, create.text
    body = create.json()
    assert body["name"] == name
    pid = body["id"]

    get_r = await client.get(f"/api/v1/prompts/{pid}", headers=h)
    assert get_r.status_code == 200

    ver = await client.post(
        f"/api/v1/prompts/{pid}/versions",
        json={"version": "1.1.0", "template": "Hi {{name}}", "variables": ["name"]},
        headers=h,
    )
    assert ver.status_code == 201, ver.text
    assert ver.json()["template"] == "Hi {{name}}"
