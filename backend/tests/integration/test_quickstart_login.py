"""Regression guard for the README's one-minute demo (issue #11).

The reporter saw an Internal Server Error signing in to the demo stack with
the documented admin credentials. Extensive live reproduction of the exact
``make demo`` repro (fresh volumes, immediate first login, concurrent logins,
the full browser UI flow) did not reproduce a failure on current ``main``,
and every existing test that logs in as admin already exercises this code
path. This test pins the literal, documented credentials so a regression
here fails CI instead of only showing up for a stranger following the
README.
"""
from __future__ import annotations

import pytest

from app.core.config import settings

pytestmark = pytest.mark.integration


async def test_documented_admin_credentials_match_config_defaults():
    """The README tells a stranger to sign in as admin@localhost / admin-change-me."""
    assert settings.admin_email == "admin@localhost"
    assert settings.admin_password == "admin-change-me"


async def test_login_with_documented_admin_credentials_succeeds(client):
    """POST /auth/login with the README's literal demo credentials must return 200."""
    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": "admin@localhost", "password": "admin-change-me"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["access_token"]
    assert body["token_type"] == "bearer"
    assert "auth_token" in resp.cookies


async def test_login_with_documented_admin_credentials_succeeds_twice_concurrently(client):
    """Guard against a double-submit / race turning the second sign-in into a 500."""
    import asyncio

    async def _login():
        return await client.post(
            "/api/v1/auth/login",
            data={"username": "admin@localhost", "password": "admin-change-me"},
        )

    first, second = await asyncio.gather(_login(), _login())
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
