"""Shared helpers for API integration tests."""
from __future__ import annotations

import httpx

from app.core.config import settings


async def admin_headers(client: httpx.AsyncClient) -> dict[str, str]:
    """Bearer token for default admin user."""
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
