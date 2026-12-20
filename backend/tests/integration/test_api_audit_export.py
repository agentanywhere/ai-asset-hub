"""Integration tests for audit CEF export and prune (admin)."""
import pytest

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_audit_export_cef_streams_lines(client):
    from app.core.config import settings

    h = await admin_headers(client)

    r = await client.get("/api/v1/audit/export/cef?limit=50", headers=h)
    if settings.edition != "enterprise":
        assert r.status_code == 403, r.text
        return
    assert r.status_code == 200
    text = r.text
    assert "CEF:0|" in text
    assert "\n" in text or text.startswith("CEF:")


@pytest.mark.integration
async def test_audit_prune_smoke_large_retention(client):
    from app.core.config import settings

    h = await admin_headers(client)
    # AuditPruneBody caps retention_days at 3650 (see audit_api.AuditPruneBody).
    r = await client.post(
        "/api/v1/audit/prune",
        headers=h,
        json={"retention_days": 3650, "max_deleted": 100},
    )
    if settings.edition != "enterprise":
        assert r.status_code == 403, r.text
        return
    assert r.status_code == 200
    body = r.json()
    assert body.get("deleted", -1) >= 0
    assert "retention_days" in body
