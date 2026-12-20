"""Discovery feeds enforce catalog visibility, including public cross-tenant reads."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import pytest

from app.core.analytics import record_usage
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from tests.integration.helpers import admin_headers

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        settings.edition != "enterprise",
        reason="Tenant-isolated discovery is supplied by the Commercial plugin",
    ),
]


@dataclass(frozen=True)
class DiscoveryTenantCase:
    admin: dict[str, str]
    headers_a: dict[str, str]
    user_a_id: str
    org_a_id: str
    private_b_id: str
    public_b_id: str
    center_a_id: str
    private_b_name: str
    public_b_name: str


async def _create_case(client, monkeypatch) -> DiscoveryTenantCase:
    monkeypatch.setattr(settings, "edition", "enterprise")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "organization")
    monkeypatch.setattr(settings, "tenant_admin_bypass", True)

    admin = await admin_headers(client)
    suffix = uuid.uuid4().hex[:10]
    org_a = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": f"Discovery Org A {suffix}", "slug": f"disc-a-{suffix}"},
        headers=admin,
    )
    org_b = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": f"Discovery Org B {suffix}", "slug": f"disc-b-{suffix}"},
        headers=admin,
    )
    assert org_a.status_code == 201, org_a.text
    assert org_b.status_code == 201, org_b.text
    org_a_id = org_a.json()["id"]
    org_b_id = org_b.json()["id"]

    password = "DiscoveryTenantPass123!"
    reg_a = await client.post(
        "/api/v1/auth/register",
        headers=admin,
        json={
            "email": f"disc-a-{suffix}@example.com",
            "password": password,
            "role": "editor",
            "organization_id": org_a_id,
        },
    )
    reg_b = await client.post(
        "/api/v1/auth/register",
        headers=admin,
        json={
            "email": f"disc-b-{suffix}@example.com",
            "password": password,
            "role": "editor",
            "organization_id": org_b_id,
        },
    )
    assert reg_a.status_code == 201, reg_a.text
    assert reg_b.status_code == 201, reg_b.text
    user_a_id = reg_a.json()["id"]
    assert (
        await client.patch(
            f"/api/v1/enterprise/users/{user_a_id}",
            headers=admin,
            json={"organization_id": org_a_id},
        )
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/enterprise/users/{reg_b.json()['id']}",
            headers=admin,
            json={"organization_id": org_b_id},
        )
    ).status_code == 200

    login_a = await client.post(
        "/api/v1/auth/login",
        data={"username": f"disc-a-{suffix}@example.com", "password": password},
    )
    login_b = await client.post(
        "/api/v1/auth/login",
        data={"username": f"disc-b-{suffix}@example.com", "password": password},
    )
    assert login_a.status_code == 200, login_a.text
    assert login_b.status_code == 200, login_b.text
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    shared_tag = f"discovery-shared-{suffix}"
    private_b_name = f"discovery-private-b-{suffix}"
    public_b_name = f"discovery-public-b-{suffix}"
    private_b = await client.post(
        "/api/v1/models",
        headers=headers_b,
        json={"name": private_b_name, "tags": [shared_tag]},
    )
    public_b = await client.post(
        "/api/v1/models",
        headers=headers_b,
        json={"name": public_b_name, "tags": [shared_tag]},
    )
    center_a = await client.post(
        "/api/v1/models",
        headers=headers_a,
        json={"name": f"discovery-center-a-{suffix}", "tags": [shared_tag]},
    )
    assert private_b.status_code == 201, private_b.text
    assert public_b.status_code == 201, public_b.text
    assert center_a.status_code == 201, center_a.text
    public_b_id = public_b.json()["id"]
    published = await client.patch(
        f"/api/v1/models/{public_b_id}",
        headers=admin,
        json={"is_public": True},
    )
    assert published.status_code == 200, published.text
    assert published.json()["is_public"] is True

    return DiscoveryTenantCase(
        admin=admin,
        headers_a=headers_a,
        user_a_id=user_a_id,
        org_a_id=org_a_id,
        private_b_id=private_b.json()["id"],
        public_b_id=public_b_id,
        center_a_id=center_a.json()["id"],
        private_b_name=private_b_name,
        public_b_name=public_b_name,
    )


def _ids(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {row["id"] for row in response.json()}


def _assert_private_hidden_public_visible(ids: set[str], case: DiscoveryTenantCase) -> None:
    assert case.private_b_id not in ids
    assert case.public_b_id in ids


@pytest.mark.integration
async def test_discovery_recent_scopes_private_and_keeps_public(client, monkeypatch):
    case = await _create_case(client, monkeypatch)
    response = await client.get("/api/v1/discovery/recent?limit=50", headers=case.headers_a)
    _assert_private_hidden_public_visible(_ids(response), case)


@pytest.mark.integration
async def test_discovery_trending_scopes_private_and_keeps_public(client, monkeypatch):
    case = await _create_case(client, monkeypatch)
    async with AsyncSessionLocal() as db:
        for _ in range(8):
            await record_usage(
                db,
                event_type="view",
                asset_type="model",
                asset_id=case.private_b_id,
                organization_id=case.org_a_id,
            )
        for _ in range(7):
            await record_usage(
                db,
                event_type="view",
                asset_type="model",
                asset_id=case.public_b_id,
                organization_id=case.org_a_id,
            )
        await db.commit()

    response = await client.get("/api/v1/discovery/trending?limit=50", headers=case.headers_a)
    _assert_private_hidden_public_visible(_ids(response), case)


@pytest.mark.integration
async def test_discovery_featured_scopes_private_and_keeps_public(client, monkeypatch):
    case = await _create_case(client, monkeypatch)
    for order, asset_id in enumerate((case.private_b_id, case.public_b_id)):
        pinned = await client.post(
            "/api/v1/discovery/featured",
            headers=case.admin,
            json={"asset_type": "model", "asset_id": asset_id, "sort_order": order},
        )
        assert pinned.status_code == 201, pinned.text

    response = await client.get("/api/v1/discovery/featured", headers=case.headers_a)
    _assert_private_hidden_public_visible(_ids(response), case)


@pytest.mark.integration
async def test_discovery_recommendations_scope_private_and_keep_public(client, monkeypatch):
    case = await _create_case(client, monkeypatch)
    response = await client.get(
        "/api/v1/discovery/recommendations",
        headers=case.headers_a,
        params={"asset_type": "model", "asset_id": case.center_a_id, "limit": 30},
    )
    _assert_private_hidden_public_visible(_ids(response), case)


@pytest.mark.integration
async def test_discovery_for_you_scopes_private_and_keeps_public(client, monkeypatch):
    case = await _create_case(client, monkeypatch)
    async with AsyncSessionLocal() as db:
        for asset_id in (case.private_b_id, case.public_b_id):
            await record_usage(
                db,
                event_type="view",
                asset_type="model",
                asset_id=asset_id,
                user_id=case.user_a_id,
                organization_id=case.org_a_id,
            )
        await db.commit()

    response = await client.get("/api/v1/discovery/for-you?limit=50", headers=case.headers_a)
    _assert_private_hidden_public_visible(_ids(response), case)
