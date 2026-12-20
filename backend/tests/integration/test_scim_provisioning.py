"""SCIM 2.0 user provisioning (Enterprise + org bearer token)."""

import uuid

import pytest

from app.core.config import settings
from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_scim_requires_enterprise_or_token(client):
    r = await client.get("/api/v1/scim/v2/ServiceProviderConfig")
    if settings.edition != "enterprise":
        assert r.status_code == 403
        return
    assert r.status_code == 401


@pytest.mark.integration
async def test_scim_user_lifecycle_when_enterprise(client):
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition only")

    h = await admin_headers(client)
    slug = f"scim-{uuid.uuid4().hex[:10]}"
    r_org = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "SCIM Test Org", "slug": slug},
        headers=h,
    )
    assert r_org.status_code == 201, r_org.text
    org_id = r_org.json()["id"]
    assert r_org.json().get("scim_token_configured") is False

    r_tok = await client.post(f"/api/v1/enterprise/organizations/{org_id}/scim-token", headers=h)
    assert r_tok.status_code == 201, r_tok.text
    token = r_tok.json()["token"]
    assert token.startswith("scim_")

    r_org2 = await client.get("/api/v1/enterprise/organizations", headers=h)
    assert r_org2.status_code == 200
    row = next((x for x in r_org2.json() if x["id"] == org_id), None)
    assert row is not None
    assert row.get("scim_token_configured") is True

    scim_h = {"Authorization": f"Bearer {token}"}
    r_cfg = await client.get("/api/v1/scim/v2/ServiceProviderConfig", headers=scim_h)
    assert r_cfg.status_code == 200
    assert r_cfg.headers.get("content-type", "").startswith("application/scim+json")

    email = f"scim.user.{uuid.uuid4().hex[:8]}@example.com"
    r_create = await client.post(
        "/api/v1/scim/v2/Users",
        headers={**scim_h, "Content-Type": "application/scim+json"},
        json={
            "schemas": [
                "urn:ietf:params:scim:schemas:core:2.0:User",
                "urn:shephertz:aihub:scim:schemas:extension:2.0:User",
            ],
            "userName": email,
            "active": True,
            "externalId": "ext-" + uuid.uuid4().hex[:12],
            "name": {"formatted": "SCIM User"},
            "urn:shephertz:aihub:scim:schemas:extension:2.0:User": {"role": "editor"},
        },
    )
    assert r_create.status_code == 201, r_create.text
    uid = r_create.json()["id"]
    assert r_create.json()["userName"] == email

    r_get = await client.get(f"/api/v1/scim/v2/Users/{uid}", headers=scim_h)
    assert r_get.status_code == 200

    r_list = await client.get(
        "/api/v1/scim/v2/Users",
        headers=scim_h,
        params={"filter": f'userName eq "{email}"'},
    )
    assert r_list.status_code == 200
    assert r_list.json()["totalResults"] >= 1

    r_patch = await client.patch(
        f"/api/v1/scim/v2/Users/{uid}",
        headers={**scim_h, "Content-Type": "application/scim+json"},
        json={
            "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
            "Operations": [{"op": "replace", "path": "active", "value": False}],
        },
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["active"] is False

    r_del = await client.delete(f"/api/v1/scim/v2/Users/{uid}", headers=scim_h)
    assert r_del.status_code == 204

    r_rev = await client.delete(f"/api/v1/enterprise/organizations/{org_id}/scim-token", headers=h)
    assert r_rev.status_code == 204


@pytest.mark.integration
async def test_scim_groups_hub_role_mapping_when_enterprise(client):
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition only")

    h = await admin_headers(client)
    slug = f"scim-grp-{uuid.uuid4().hex[:10]}"
    r_org = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "SCIM Group Org", "slug": slug},
        headers=h,
    )
    assert r_org.status_code == 201, r_org.text
    org_id = r_org.json()["id"]

    r_tok = await client.post(f"/api/v1/enterprise/organizations/{org_id}/scim-token", headers=h)
    assert r_tok.status_code == 201, r_tok.text
    token = r_tok.json()["token"]
    scim_h = {"Authorization": f"Bearer {token}"}

    email = f"scim.grp.{uuid.uuid4().hex[:8]}@example.com"
    r_create = await client.post(
        "/api/v1/scim/v2/Users",
        headers={**scim_h, "Content-Type": "application/scim+json"},
        json={
            "schemas": [
                "urn:ietf:params:scim:schemas:core:2.0:User",
                "urn:shephertz:aihub:scim:schemas:extension:2.0:User",
            ],
            "userName": email,
            "active": True,
            "externalId": "ext-grp-" + uuid.uuid4().hex[:12],
            "name": {"formatted": "Group Member"},
            "urn:shephertz:aihub:scim:schemas:extension:2.0:User": {"role": "viewer"},
        },
    )
    assert r_create.status_code == 201, r_create.text
    uid = r_create.json()["id"]

    r_grp = await client.post(
        "/api/v1/scim/v2/Groups",
        headers={**scim_h, "Content-Type": "application/scim+json"},
        json={
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:Group"],
            "displayName": "Hub-Admins",
            "externalId": "grp-ext-" + uuid.uuid4().hex[:12],
            "members": [{"value": uid}],
        },
    )
    assert r_grp.status_code == 201, r_grp.text
    gid = r_grp.json()["id"]

    r_map = await client.post(
        f"/api/v1/enterprise/organizations/{org_id}/scim-group-mappings",
        headers=h,
        json={"group_id": gid, "mapping_kind": "hub_role", "hub_role": "admin"},
    )
    assert r_map.status_code == 201, r_map.text

    r_user = await client.get(f"/api/v1/scim/v2/Users/{uid}", headers=scim_h)
    assert r_user.status_code == 200
    ext = r_user.json().get("urn:shephertz:aihub:scim:schemas:extension:2.0:User") or {}
    assert ext.get("role") == "admin"

    await client.delete(f"/api/v1/enterprise/organizations/{org_id}/scim-token", headers=h)
