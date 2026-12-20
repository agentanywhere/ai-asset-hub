"""E2E-style tenant isolation: org A editor cannot read org B model (organization mode)."""

import uuid

import pytest

from app.core.config import settings
from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_editor_in_org_a_cannot_get_model_owned_by_org_b(client):
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition required")
    if settings.tenant_isolation_mode != "organization":
        pytest.fail(
            "TENANT_ISOLATION_MODE=organization required for org isolation assertions "
            f"(got {settings.tenant_isolation_mode!r}; set it in the coverage/test env)"
        )

    admin_h = await admin_headers(client)

    slug_a = f"iso-a-{uuid.uuid4().hex[:8]}"
    slug_b = f"iso-b-{uuid.uuid4().hex[:8]}"
    org_a = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Iso Org A", "slug": slug_a},
        headers=admin_h,
    )
    org_b = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Iso Org B", "slug": slug_b},
        headers=admin_h,
    )
    assert org_a.status_code == 201, org_a.text
    assert org_b.status_code == 201, org_b.text
    org_a_id = org_a.json()["id"]
    org_b_id = org_b.json()["id"]

    email_a = f"editor-a-{uuid.uuid4().hex[:10]}@example.com"
    email_b = f"editor-b-{uuid.uuid4().hex[:10]}@example.com"
    pwd = "test-password-12345678"

    reg_a = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_a, "password": pwd, "role": "editor"},
    )
    reg_b = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_b, "password": pwd, "role": "editor"},
    )
    assert reg_a.status_code == 201, reg_a.text
    assert reg_b.status_code == 201, reg_b.text
    user_a_id = reg_a.json()["id"]
    user_b_id = reg_b.json()["id"]

    pa = await client.patch(
        f"/api/v1/enterprise/users/{user_a_id}",
        headers=admin_h,
        json={"organization_id": org_a_id},
    )
    pb = await client.patch(
        f"/api/v1/enterprise/users/{user_b_id}",
        headers=admin_h,
        json={"organization_id": org_b_id},
    )
    assert pa.status_code == 200, pa.text
    assert pb.status_code == 200, pb.text

    login_b = await client.post(
        "/api/v1/auth/login",
        data={"username": email_b, "password": pwd},
    )
    assert login_b.status_code == 200
    token_b = login_b.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    model_name = f"private-b-model-{uuid.uuid4().hex[:10]}"
    create_b = await client.post(
        "/api/v1/models",
        headers=headers_b,
        json={
            "name": model_name,
            "description": "org B only",
            "owner": "b-team",
            "tags": ["isolation"],
        },
    )
    assert create_b.status_code == 201, create_b.text
    model_id = create_b.json()["id"]

    login_a = await client.post(
        "/api/v1/auth/login",
        data={"username": email_a, "password": pwd},
    )
    assert login_a.status_code == 200
    token_a = login_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    leak = await client.get(f"/api/v1/models/{model_id}", headers=headers_a)
    assert leak.status_code == 404

    listed = await client.get("/api/v1/models?limit=200", headers=headers_a)
    assert listed.status_code == 200
    payload = listed.json()
    rows = payload["items"] if isinstance(payload, dict) and "items" in payload else payload
    ids = {m["id"] for m in rows}
    assert model_id not in ids


@pytest.mark.integration
async def test_foreign_editor_cannot_mutate_public_model_from_other_org(client):
    """Public catalogue visibility is read-only across tenants.

    Factory GET uses ``catalog_access_predicate`` (includes ``is_public``).
    Mutations must use write scope so a foreign editor cannot PATCH/archive
    another organisation's public model after locating it via GET.
    """
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition required")
    if settings.tenant_isolation_mode != "organization":
        pytest.fail(
            "TENANT_ISOLATION_MODE=organization required for public-model write-scope "
            f"assertions (got {settings.tenant_isolation_mode!r})"
        )

    admin_h = await admin_headers(client)

    slug_a = f"pub-a-{uuid.uuid4().hex[:8]}"
    slug_b = f"pub-b-{uuid.uuid4().hex[:8]}"
    org_a = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Public Org A", "slug": slug_a},
        headers=admin_h,
    )
    org_b = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Public Org B", "slug": slug_b},
        headers=admin_h,
    )
    assert org_a.status_code == 201, org_a.text
    assert org_b.status_code == 201, org_b.text
    org_a_id = org_a.json()["id"]
    org_b_id = org_b.json()["id"]

    email_a = f"pub-a-{uuid.uuid4().hex[:10]}@example.com"
    email_b = f"pub-b-{uuid.uuid4().hex[:10]}@example.com"
    pwd = "test-password-12345678"

    reg_a = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_a, "password": pwd, "role": "editor"},
    )
    reg_b = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_b, "password": pwd, "role": "editor"},
    )
    assert reg_a.status_code == 201, reg_a.text
    assert reg_b.status_code == 201, reg_b.text

    pa = await client.patch(
        f"/api/v1/enterprise/users/{reg_a.json()['id']}",
        headers=admin_h,
        json={"organization_id": org_a_id},
    )
    pb = await client.patch(
        f"/api/v1/enterprise/users/{reg_b.json()['id']}",
        headers=admin_h,
        json={"organization_id": org_b_id},
    )
    assert pa.status_code == 200, pa.text
    assert pb.status_code == 200, pb.text

    login_a = await client.post(
        "/api/v1/auth/login",
        data={"username": email_a, "password": pwd},
    )
    assert login_a.status_code == 200
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    model_name = f"public-a-model-{uuid.uuid4().hex[:10]}"
    create_a = await client.post(
        "/api/v1/models",
        headers=headers_a,
        json={
            "name": model_name,
            "description": "org A public candidate",
            "owner": "a-team",
            "tags": ["public-scope"],
        },
    )
    assert create_a.status_code == 201, create_a.text
    model_id = create_a.json()["id"]

    publish = await client.patch(
        f"/api/v1/models/{model_id}",
        headers=admin_h,
        json={"is_public": True},
    )
    assert publish.status_code == 200, publish.text
    assert publish.json()["is_public"] is True

    login_b = await client.post(
        "/api/v1/auth/login",
        data={"username": email_b, "password": pwd},
    )
    assert login_b.status_code == 200
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    visible = await client.get(f"/api/v1/models/{model_id}", headers=headers_b)
    assert visible.status_code == 200, visible.text
    assert visible.json()["is_public"] is True

    patched = await client.patch(
        f"/api/v1/models/{model_id}",
        headers=headers_b,
        json={"description": "should-not-stick"},
    )
    assert patched.status_code == 404, patched.text
    assert patched.json()["detail"]["code"] == "asset.not_found"

    archived = await client.delete(f"/api/v1/models/{model_id}", headers=headers_b)
    assert archived.status_code == 404, archived.text

    still_ok = await client.patch(
        f"/api/v1/models/{model_id}",
        headers=headers_a,
        json={"description": "owner may still edit"},
    )
    assert still_ok.status_code == 200, still_ok.text
    assert still_ok.json()["description"] == "owner may still edit"


@pytest.mark.integration
async def test_foreign_editor_cannot_mutate_module_package_routes(client):
    """Module upload/approve/supply-chain must use tenant write scope (not bare id lookup)."""
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition required")
    if settings.tenant_isolation_mode != "organization":
        pytest.fail(
            "TENANT_ISOLATION_MODE=organization required for module write-scope "
            f"assertions (got {settings.tenant_isolation_mode!r})"
        )

    admin_h = await admin_headers(client)
    slug_a = f"mod-a-{uuid.uuid4().hex[:8]}"
    slug_b = f"mod-b-{uuid.uuid4().hex[:8]}"
    org_a = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Mod Org A", "slug": slug_a},
        headers=admin_h,
    )
    org_b = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Mod Org B", "slug": slug_b},
        headers=admin_h,
    )
    assert org_a.status_code == 201, org_a.text
    assert org_b.status_code == 201, org_b.text
    org_a_id = org_a.json()["id"]
    org_b_id = org_b.json()["id"]

    pwd = "test-password-12345678"
    email_a = f"mod-a-{uuid.uuid4().hex[:10]}@example.com"
    email_b = f"mod-b-{uuid.uuid4().hex[:10]}@example.com"
    reg_a = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_a, "password": pwd, "role": "editor"},
    )
    reg_b = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email_b, "password": pwd, "role": "editor"},
    )
    assert reg_a.status_code == 201, reg_a.text
    assert reg_b.status_code == 201, reg_b.text
    assert (
        await client.patch(
            f"/api/v1/enterprise/users/{reg_a.json()['id']}",
            headers=admin_h,
            json={"organization_id": org_a_id},
        )
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/enterprise/users/{reg_b.json()['id']}",
            headers=admin_h,
            json={"organization_id": org_b_id},
        )
    ).status_code == 200

    login_a = await client.post("/api/v1/auth/login", data={"username": email_a, "password": pwd})
    login_b = await client.post("/api/v1/auth/login", data={"username": email_b, "password": pwd})
    assert login_a.status_code == 200 and login_b.status_code == 200
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    created = await client.post(
        "/api/v1/modules",
        headers=headers_a,
        json={"name": f"iso-mod-{uuid.uuid4().hex[:8]}", "description": "tenant A module"},
    )
    assert created.status_code == 201, created.text
    mid = created.json()["id"]
    ver = await client.post(
        f"/api/v1/modules/{mid}/versions",
        headers=headers_a,
        json={"version": "0.1.0", "changelog": "iso"},
    )
    assert ver.status_code == 201, ver.text
    vid = ver.json()["id"]

    foreign_upload = await client.post(
        f"/api/v1/modules/{mid}/versions/{vid}/upload",
        headers=headers_b,
        files={"file": ("pkg.tgz", b"foreign-bytes", "application/gzip")},
    )
    assert foreign_upload.status_code == 404, foreign_upload.text

    foreign_sc = await client.patch(
        f"/api/v1/modules/{mid}/versions/{vid}/supply-chain",
        headers=headers_b,
        json={"signature_b64": "YWJj", "signing_key_id": "k1"},
    )
    assert foreign_sc.status_code == 404, foreign_sc.text

    own_upload = await client.post(
        f"/api/v1/modules/{mid}/versions/{vid}/upload",
        headers=headers_a,
        files={"file": ("pkg.tgz", b"owner-bytes", "application/gzip")},
    )
    assert own_upload.status_code == 200, own_upload.text
