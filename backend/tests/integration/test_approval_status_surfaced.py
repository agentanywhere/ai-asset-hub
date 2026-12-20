"""Integration tests: approval_status is surfaced in asset responses.

Creates a model as admin (which gets approval_status='approved' by default)
and verifies the field is present in both the create response and subsequent GET.

Run with:
    DATABASE_URL=... pytest backend/tests/integration/test_approval_status_surfaced.py -v
"""
from __future__ import annotations

import uuid

import pytest


pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:8]


async def _login(client) -> dict[str, str]:
    from app.core.config import settings
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------------------------------------------------------------------------
# approval_status present on create + get
# ---------------------------------------------------------------------------

APPROVAL_TYPES = [
    ("model", "/api/v1/models", lambda s: {"name": f"as-model-{s}"}),
    ("dataset", "/api/v1/datasets", lambda s: {"name": f"as-dataset-{s}"}),
    ("prompt", "/api/v1/prompts", lambda s: {"name": f"as-prompt-{s}"}),
    ("application", "/api/v1/applications", lambda s: {"name": f"as-app-{s}"}),
    ("tool", "/api/v1/tools", lambda s: {"name": f"as-tool-{s}"}),
    ("artifact", "/api/v1/artifacts", lambda s: {"name": f"as-artifact-{s}"}),
]


@pytest.mark.parametrize("type_name,route,body_fn", APPROVAL_TYPES)
async def test_approval_status_in_create_response(client, type_name, route, body_fn):
    headers = await _login(client)
    r = await client.post(route, json=body_fn(_uid()), headers=headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert "approval_status" in body, (
        f"{type_name} create response missing approval_status field"
    )
    # Admin creates should resolve to 'approved' (or pending depending on config).
    assert body["approval_status"] in ("approved", "pending", "rejected"), (
        f"Unexpected approval_status value: {body['approval_status']}"
    )


@pytest.mark.parametrize("type_name,route,body_fn", APPROVAL_TYPES)
async def test_approval_status_in_get_response(client, type_name, route, body_fn):
    headers = await _login(client)
    r_create = await client.post(route, json=body_fn(_uid()), headers=headers)
    assert r_create.status_code == 201
    asset_id = r_create.json()["id"]

    r_get = await client.get(f"{route}/{asset_id}", headers=headers)
    assert r_get.status_code == 200, r_get.text
    assert "approval_status" in r_get.json(), (
        f"{type_name} GET response missing approval_status field"
    )
