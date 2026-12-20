"""Lineage graph node names must not leak cross-tenant entity labels."""

from __future__ import annotations

import uuid

import pytest

from app.core.config import settings
from tests.integration.helpers import admin_headers

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        settings.edition != "enterprise",
        reason="Lineage graph and tenant scope are supplied by the Commercial plugin",
    ),
]


@pytest.mark.integration
async def test_lineage_graph_hides_foreign_org_entity_name(client, monkeypatch):
    """Org A must not learn Org B's model name via GET /lineage/graph node hydration."""
    monkeypatch.setattr(settings, "edition", "enterprise")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "organization")
    monkeypatch.setattr(settings, "tenant_admin_bypass", True)

    admin = await admin_headers(client)
    suffix = uuid.uuid4().hex[:10]
    org_b_secret_name = f"org-b-secret-model-{suffix}"

    org_a = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": f"Lineage Org A {suffix}", "slug": f"lin-a-{suffix}"},
        headers=admin,
    )
    org_b = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": f"Lineage Org B {suffix}", "slug": f"lin-b-{suffix}"},
        headers=admin,
    )
    assert org_a.status_code == 201, org_a.text
    assert org_b.status_code == 201, org_b.text
    org_a_id = org_a.json()["id"]
    org_b_id = org_b.json()["id"]

    password = "LineageTenantPass123!"
    reg_a = await client.post(
        "/api/v1/auth/register",
        headers=admin,
        json={
            "email": f"lin-a-{suffix}@example.com",
            "password": password,
            "role": "editor",
            "organization_id": org_a_id,
        },
    )
    reg_b = await client.post(
        "/api/v1/auth/register",
        headers=admin,
        json={
            "email": f"lin-b-{suffix}@example.com",
            "password": password,
            "role": "editor",
            "organization_id": org_b_id,
        },
    )
    assert reg_a.status_code == 201, reg_a.text
    assert reg_b.status_code == 201, reg_b.text
    assert (
        await client.patch(
            f"/api/v1/enterprise/users/{reg_a.json()['id']}",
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
        data={"username": f"lin-a-{suffix}@example.com", "password": password},
    )
    login_b = await client.post(
        "/api/v1/auth/login",
        data={"username": f"lin-b-{suffix}@example.com", "password": password},
    )
    assert login_a.status_code == 200, login_a.text
    assert login_b.status_code == 200, login_b.text
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    model_a_name = f"org-a-center-model-{suffix}"
    model_a = await client.post(
        "/api/v1/models",
        headers=headers_a,
        json={"name": model_a_name},
    )
    model_b = await client.post(
        "/api/v1/models",
        headers=headers_b,
        json={"name": org_b_secret_name},
    )
    assert model_a.status_code == 201, model_a.text
    assert model_b.status_code == 201, model_b.text
    model_a_id = model_a.json()["id"]
    model_b_id = model_b.json()["id"]

    edge = await client.post(
        "/api/v1/lineage/edges",
        headers=admin,
        json={
            "from_asset_type": "model",
            "from_asset_id": model_a_id,
            "to_asset_type": "model",
            "to_asset_id": model_b_id,
            "relation": "derived_from",
        },
    )
    assert edge.status_code == 201, edge.text

    graph = await client.get(
        "/api/v1/lineage/graph",
        headers=headers_a,
        params={"center_type": "model", "center_id": model_a_id},
    )
    assert graph.status_code == 200, graph.text
    body = graph.json()
    names = {n["name"] for n in body["nodes"]}
    assert model_a_name in names
    assert org_b_secret_name not in names, (
        f"org B model name leaked via lineage graph nodes: {names!r}"
    )


@pytest.mark.integration
async def test_lineage_graph_resolves_same_org_names(client, monkeypatch):
    """Same-organisation lineage still hydrates real names (not blanked by the fix)."""
    monkeypatch.setattr(settings, "edition", "enterprise")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "organization")
    monkeypatch.setattr(settings, "tenant_admin_bypass", True)

    admin = await admin_headers(client)
    suffix = uuid.uuid4().hex[:10]
    org = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": f"Lineage Same Org {suffix}", "slug": f"lin-same-{suffix}"},
        headers=admin,
    )
    assert org.status_code == 201, org.text
    org_id = org.json()["id"]

    password = "LineageSameOrgPass123!"
    reg = await client.post(
        "/api/v1/auth/register",
        headers=admin,
        json={
            "email": f"lin-same-{suffix}@example.com",
            "password": password,
            "role": "editor",
            "organization_id": org_id,
        },
    )
    assert reg.status_code == 201, reg.text
    assert (
        await client.patch(
            f"/api/v1/enterprise/users/{reg.json()['id']}",
            headers=admin,
            json={"organization_id": org_id},
        )
    ).status_code == 200

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": f"lin-same-{suffix}@example.com", "password": password},
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    parent_name = f"same-org-parent-{suffix}"
    child_name = f"same-org-child-{suffix}"
    parent = await client.post("/api/v1/models", headers=headers, json={"name": parent_name})
    child = await client.post("/api/v1/models", headers=headers, json={"name": child_name})
    assert parent.status_code == 201, parent.text
    assert child.status_code == 201, child.text
    parent_id = parent.json()["id"]
    child_id = child.json()["id"]

    edge = await client.post(
        "/api/v1/lineage/edges",
        headers=headers,
        json={
            "from_asset_type": "model",
            "from_asset_id": parent_id,
            "to_asset_type": "model",
            "to_asset_id": child_id,
            "relation": "derived_from",
        },
    )
    assert edge.status_code == 201, edge.text

    graph = await client.get(
        "/api/v1/lineage/graph",
        headers=headers,
        params={"center_type": "model", "center_id": parent_id},
    )
    assert graph.status_code == 200, graph.text
    names = {n["name"] for n in graph.json()["nodes"]}
    assert parent_name in names
    assert child_name in names
