"""Integration: auth rate limiting (Phase 0.4)."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.rate_limit import reset_memory_store_for_tests
from app.models.audit_unified import AuditEvent


@pytest.fixture(autouse=True)
def _force_memory_limiter(monkeypatch):
    reset_memory_store_for_tests()

    async def _no_redis():
        return None

    monkeypatch.setattr("app.core.rate_limit._get_redis", _no_redis)
    yield
    reset_memory_store_for_tests()


@pytest.mark.integration
async def test_six_logins_return_429_with_retry_after(client):
    account = "rl-victim-six@example.com"
    last = None
    for i in range(6):
        last = await client.post(
            "/api/v1/auth/login",
            data={"username": account, "password": "wrong-password"},
        )
        if i < 5:
            assert last.status_code == 401, last.text
        else:
            assert last.status_code == 429, last.text
    assert last is not None
    assert last.headers.get("Retry-After")
    body = last.json()
    detail = body.get("detail")
    assert isinstance(detail, dict)
    assert detail.get("code") == "rate_limit.exceeded"
    assert "retry_after" in detail


@pytest.mark.integration
async def test_rate_limit_is_per_account_not_only_ip(client):
    locked_account = "rl-victim-scoped@example.com"
    for _ in range(5):
        r = await client.post(
            "/api/v1/auth/login",
            data={"username": locked_account, "password": "wrong"},
        )
        assert r.status_code == 401
    locked = await client.post(
        "/api/v1/auth/login",
        data={"username": locked_account, "password": "wrong"},
    )
    assert locked.status_code == 429

    other = await client.post(
        "/api/v1/auth/login",
        data={"username": "other-unrelated@example.com", "password": "wrong"},
    )
    assert other.status_code == 401


@pytest.mark.integration
async def test_lockout_writes_audit_event(client):
    account = "rl-victim-audit@example.com"
    for _ in range(5):
        await client.post(
            "/api/v1/auth/login",
            data={"username": account, "password": "wrong"},
        )
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": account, "password": "wrong"},
    )
    assert r.status_code == 429

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AuditEvent)
            .where(AuditEvent.action == "rate_limit_lockout")
            .order_by(AuditEvent.created_at.desc())
            .limit(10)
        )
        rows = list(result.scalars().all())
    assert any(
        (row.details or {}).get("account") == account for row in rows
    ), f"expected rate_limit_lockout audit for {account}, got {[(r.action, r.details) for r in rows]}"
