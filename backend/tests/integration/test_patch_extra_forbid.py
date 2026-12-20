"""Unknown request fields must never be silently discarded."""
from __future__ import annotations

import uuid

import pytest

pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:8]


async def _login(client) -> dict[str, str]:
    from app.core.config import settings

    response = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


ASSET_CONFIGS = [
    pytest.param("/api/v1/models", "model", {}, id="model"),
    pytest.param("/api/v1/datasets", "dataset", {}, id="dataset"),
    pytest.param(
        "/api/v1/prompts",
        "prompt",
        {"template": "Hello {name}", "variables": ["name"]},
        id="prompt",
    ),
    pytest.param("/api/v1/applications", "application", {}, id="application"),
    pytest.param("/api/v1/tools", "tool", {}, id="tool"),
    pytest.param("/api/v1/artifacts", "artifact", {}, id="artifact"),
    pytest.param("/api/v1/modules", "module", {}, id="module"),
]


def _asset_body(label: str) -> dict:
    return {"name": f"{label}-{_uid()}", "description": "strict schema test"}


@pytest.mark.parametrize(("route", "label", "version_fields"), ASSET_CONFIGS)
async def test_asset_create_unknown_field_returns_422(
    client, route, label, version_fields
):
    headers = await _login(client)
    body = _asset_body(label)
    body["unknown_phase_9_field"] = "must not be discarded"

    response = await client.post(route, json=body, headers=headers)

    assert response.status_code == 422, response.text


@pytest.mark.parametrize(("route", "label", "version_fields"), ASSET_CONFIGS)
async def test_asset_patch_unknown_field_returns_422(
    client, route, label, version_fields
):
    headers = await _login(client)
    created = await client.post(route, json=_asset_body(label), headers=headers)
    assert created.status_code == 201, created.text

    response = await client.patch(
        f"{route}/{created.json()['id']}",
        json={"unknown_phase_9_field": "must not be discarded"},
        headers=headers,
    )

    assert response.status_code == 422, response.text


@pytest.mark.parametrize(("route", "label", "version_fields"), ASSET_CONFIGS)
async def test_version_create_unknown_field_returns_422(
    client, route, label, version_fields
):
    headers = await _login(client)
    created = await client.post(route, json=_asset_body(label), headers=headers)
    assert created.status_code == 201, created.text
    version_body = {
        "version": f"strict-{_uid()}",
        "unknown_phase_9_field": "must not be discarded",
        **version_fields,
    }

    response = await client.post(
        f"{route}/{created.json()['id']}/versions",
        json=version_body,
        headers=headers,
    )

    assert response.status_code == 422, response.text


@pytest.mark.parametrize(("route", "label", "version_fields"), ASSET_CONFIGS)
async def test_version_patch_unknown_field_returns_422(
    client, route, label, version_fields
):
    headers = await _login(client)
    created = await client.post(route, json=_asset_body(label), headers=headers)
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]
    version_body = {"version": f"strict-{_uid()}", **version_fields}
    version = await client.post(
        f"{route}/{asset_id}/versions", json=version_body, headers=headers
    )
    assert version.status_code == 201, version.text

    response = await client.patch(
        f"{route}/{asset_id}/versions/{version.json()['id']}",
        json={"unknown_phase_9_field": "must not be discarded"},
        headers=headers,
    )

    assert response.status_code == 422, response.text
