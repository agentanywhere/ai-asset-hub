"""Integration: CORS configuration (Phase 0.2)."""
from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.startup_checks import validate_runtime_configuration


@pytest.mark.integration
def test_wildcard_cors_with_credentials_refused_at_startup():
    s = Settings(
        debug=False,
        testing=False,
        allow_insecure_defaults=False,
        secret_key="prod-secret-key-not-default",
        admin_password="prod-admin-password",
        minio_access_key="prod-minio-user",
        minio_secret_key="prod-minio-secret",
        cors_origins="*",
        edition="community",
        license_enforcement=False,
    )
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_runtime_configuration(s, allow_credentials=True)


@pytest.mark.integration
async def test_configured_origin_is_echoed(client):
    origin = "http://localhost:9000"
    r = await client.options(
        "/api/v1/edition",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.status_code in (200, 204)
    assert r.headers.get("access-control-allow-origin") == origin

    response = await client.get("/api/v1/edition", headers={"Origin": origin})
    exposed = {
        header.strip().lower()
        for header in response.headers.get("access-control-expose-headers", "").split(",")
    }
    assert "x-aihub-edition" in exposed


@pytest.mark.integration
async def test_unconfigured_origin_is_rejected(client):
    origin = "https://evil.example"
    r = await client.options(
        "/api/v1/edition",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    # Starlette does not echo disallowed origins
    assert r.headers.get("access-control-allow-origin") != origin
