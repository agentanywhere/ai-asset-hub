"""Edition-gated enterprise routes (run CI matrix: community + enterprise)."""
import io
import uuid
import zipfile

import pytest

from app.core.config import settings
from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_edition_endpoint_reports_edition(client):
    r = await client.get("/api/v1/edition")
    assert r.status_code == 200
    data = r.json()
    assert data.get("edition") == settings.edition
    assert data.get("version") == settings.app_version
    assert isinstance(data["version"], str) and data["version"]
    if settings.edition == "enterprise":
        assert "license_enforcement" in data
        assert "license_valid" in data


@pytest.mark.integration
async def test_compliance_pack_requires_commercial_edition(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/export/compliance-pack", headers=h)
    if settings.edition == "enterprise":
        assert r.status_code == 200
        assert r.headers.get("content-type", "").startswith("application/zip")
        assert len(r.content) > 100
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        assert "manifest.json" in names
        assert "manifest.signature.json" in names
        assert "inventory_summary.json" in names
    else:
        assert r.status_code == 403


@pytest.mark.integration
async def test_enterprise_organizations_requires_commercial_edition(client):
    h = await admin_headers(client)
    r = await client.get("/api/v1/enterprise/organizations", headers=h)
    if settings.edition == "enterprise":
        assert r.status_code == 200
        assert isinstance(r.json(), list)
    else:
        assert r.status_code == 403


@pytest.mark.integration
async def test_saml_config_json_public(client):
    r = await client.get("/api/v1/auth/saml/config")
    if settings.edition != "enterprise":
        assert r.status_code == 403
        return
    assert r.status_code == 200
    body = r.json()
    assert "enabled" in body
    assert "organization_login_supported" in body


@pytest.mark.integration
async def test_org_policy_roundtrip_when_enterprise(client):
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition only")
    h = await admin_headers(client)
    slug = f"torg-{uuid.uuid4().hex[:10]}"
    r = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Test Org Policy", "slug": slug},
        headers=h,
    )
    assert r.status_code == 201, r.text
    org_id = r.json()["id"]

    r2 = await client.get(f"/api/v1/enterprise/organizations/{org_id}/policy", headers=h)
    assert r2.status_code == 200
    pol = r2.json()
    assert pol["organization_id"] == org_id
    assert isinstance(pol["allowed_sensitivity_levels"], list)

    r3 = await client.put(
        f"/api/v1/enterprise/organizations/{org_id}/policy",
        json={
            "allowed_sensitivity_levels": ["public", "internal"],
            "blocked_license_substrings": ["gpl"],
            "allow_export_controlled": False,
        },
        headers=h,
    )
    assert r3.status_code == 200
    assert "internal" in r3.json()["allowed_sensitivity_levels"]
    assert r3.json()["allow_export_controlled"] is False


@pytest.mark.integration
async def test_org_policy_rejects_disallowed_sensitivity_on_create(client):
    """POL-002 class: allowed_sensitivity_levels must enforce on catalogue create."""
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition only")
    if settings.tenant_isolation_mode != "organization":
        pytest.fail(
            "TENANT_ISOLATION_MODE=organization required for policy stamping "
            f"(got {settings.tenant_isolation_mode!r}; set it in the coverage/test env)"
        )
    h = await admin_headers(client)
    slug = f"sens-{uuid.uuid4().hex[:10]}"
    org = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "Sens Policy Org", "slug": slug},
        headers=h,
    )
    assert org.status_code == 201, org.text
    org_id = org.json()["id"]

    put = await client.put(
        f"/api/v1/enterprise/organizations/{org_id}/policy",
        headers=h,
        json={"allowed_sensitivity_levels": ["public", "internal", "confidential"]},
    )
    assert put.status_code == 200, put.text
    assert "restricted" not in put.json()["allowed_sensitivity_levels"]

    email = f"sens-ed-{uuid.uuid4().hex[:10]}@example.com"
    pwd = "SensPass123!"
    reg = await client.post(
        "/api/v1/auth/register",
        headers=h,
        json={"email": email, "password": pwd, "role": "editor"},
    )
    assert reg.status_code == 201, reg.text
    assert (
        await client.patch(
            f"/api/v1/enterprise/users/{reg.json()['id']}",
            headers=h,
            json={"organization_id": org_id},
        )
    ).status_code == 200
    login = await client.post("/api/v1/auth/login", data={"username": email, "password": pwd})
    assert login.status_code == 200
    eh = {"Authorization": f"Bearer {login.json()['access_token']}"}

    denied = await client.post(
        "/api/v1/models",
        headers=eh,
        json={
            "name": f"restricted-{uuid.uuid4().hex[:8]}",
            "data_sensitivity": "restricted",
            "tags": ["pol"],
        },
    )
    assert denied.status_code == 400, denied.text
    assert "data_sensitivity" in (denied.text or "").lower() or "restricted" in (
        denied.text or ""
    ).lower()

    allowed = await client.post(
        "/api/v1/models",
        headers=eh,
        json={
            "name": f"internal-{uuid.uuid4().hex[:8]}",
            "data_sensitivity": "internal",
            "tags": ["pol"],
        },
    )
    assert allowed.status_code == 201, allowed.text


@pytest.mark.integration
async def test_organization_idp_roundtrip_when_enterprise(client):
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition only")
    h = await admin_headers(client)
    slug = f"idp-{uuid.uuid4().hex[:10]}"
    r = await client.post(
        "/api/v1/enterprise/organizations",
        json={"name": "IdP Test Org", "slug": slug},
        headers=h,
    )
    assert r.status_code == 201, r.text
    org_id = r.json()["id"]

    r0 = await client.get(f"/api/v1/enterprise/organizations/{org_id}/idp", headers=h)
    assert r0.status_code == 200
    body0 = r0.json()
    assert body0["organization_id"] == org_id
    assert body0["oidc_enabled"] is False

    r1 = await client.put(
        f"/api/v1/enterprise/organizations/{org_id}/idp",
        headers=h,
        json={
            "oidc_enabled": True,
            "oidc_issuer": "https://tenant.example",
            "oidc_client_id": "cid",
            "oidc_client_secret": "secret",
        },
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["oidc_client_secret_configured"] is True

    lic = await client.get("/api/v1/enterprise/license-status", headers=h)
    assert lic.status_code == 200
    assert "valid" in lic.json()


@pytest.mark.integration
async def test_compliance_report_pdf_endpoints_when_enterprise(client):
    if settings.edition != "enterprise":
        pytest.skip("Enterprise edition only")
    h = await admin_headers(client)
    for report in ("inventory", "governance", "controls", "audit_summary"):
        r = await client.get(f"/api/v1/export/compliance-report/pdf?report={report}", headers=h)
        assert r.status_code == 200, r.text
        assert r.headers.get("content-type", "").startswith("application/pdf")
        assert len(r.content) > 1000
