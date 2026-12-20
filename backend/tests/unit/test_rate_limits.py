"""Unit tests for rate-limit arithmetic (Phase 0.4)."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.core.rate_limit import (
    RateLimitRule,
    assert_under_rate_limit,
    check_rate_limit,
    login_account_rule,
    login_ip_rule,
    principal_rule,
    record_rate_limit_hit,
    reset_memory_store_for_tests,
)


@pytest.fixture(autouse=True)
def _clean_store(monkeypatch):
    """Force in-memory limiter so unit tests do not depend on Redis."""
    reset_memory_store_for_tests()

    async def _no_redis():
        return None

    monkeypatch.setattr("app.core.rate_limit._get_redis", _no_redis)
    yield
    reset_memory_store_for_tests()


@pytest.mark.asyncio
async def test_window_allows_up_to_limit():
    rule = RateLimitRule(key="t:acct", limit=3, window_seconds=60)
    await check_rate_limit(rule)
    await check_rate_limit(rule)
    await check_rate_limit(rule)
    with pytest.raises(HTTPException) as ei:
        await check_rate_limit(rule)
    assert ei.value.status_code == 429
    assert ei.value.headers.get("Retry-After")
    detail = ei.value.detail
    assert isinstance(detail, dict)
    assert detail.get("code") == "rate_limit.exceeded"
    assert "retry_after" in detail


@pytest.mark.asyncio
async def test_assert_under_does_not_consume_budget():
    rule = RateLimitRule(key="t:peek", limit=1, window_seconds=60)
    await assert_under_rate_limit(rule)
    await assert_under_rate_limit(rule)
    await record_rate_limit_hit(rule)
    with pytest.raises(HTTPException) as ei:
        await assert_under_rate_limit(rule)
    assert ei.value.status_code == 429


@pytest.mark.asyncio
async def test_account_and_ip_keys_are_independent():
    acct = login_account_rule("admin@localhost")
    ip = login_ip_rule("1.2.3.4")
    # Exhaust account limit (5)
    for _ in range(5):
        await check_rate_limit(acct)
    with pytest.raises(HTTPException):
        await check_rate_limit(acct)
    # Same IP still has budget for another account key path
    await check_rate_limit(login_account_rule("other@example.com"))
    await check_rate_limit(ip)


@pytest.mark.asyncio
async def test_retry_after_positive():
    rule = RateLimitRule(key="t:ra", limit=1, window_seconds=30)
    await check_rate_limit(rule)
    with pytest.raises(HTTPException) as ei:
        await check_rate_limit(rule)
    assert int(ei.value.headers["Retry-After"]) >= 1


@pytest.mark.asyncio
async def test_api_key_principal_tier():
    rule = principal_rule("api-key-fingerprint")
    assert rule.limit >= 1
    await check_rate_limit(rule)


@pytest.mark.asyncio
async def test_window_rollover_frees_budget(monkeypatch):
    """After the window advances, hits older than cutoff are pruned."""
    rule = RateLimitRule(key="t:roll", limit=2, window_seconds=10)
    # Freeze monotonic time via a controllable clock on the memory store path.
    clock = {"now": 1000.0}
    import app.core.rate_limit as rl

    real_monotonic = rl.time.monotonic

    def fake_monotonic():
        return clock["now"]

    monkeypatch.setattr(rl.time, "monotonic", fake_monotonic)
    await check_rate_limit(rule)
    await check_rate_limit(rule)
    with pytest.raises(HTTPException):
        await check_rate_limit(rule)
    clock["now"] = 1000.0 + 11  # past window
    await check_rate_limit(rule)  # allowed again
    monkeypatch.setattr(rl.time, "monotonic", real_monotonic)


@pytest.mark.asyncio
async def test_redis_hit_error_falls_back(monkeypatch):
    import app.core.rate_limit as rl

    class Flaky:
        async def zremrangebyscore(self, *a, **k):
            return 0

        async def zcard(self, *a, **k):
            raise TimeoutError("zcard timeout")

        async def zrange(self, *a, **k):
            return []

        def pipeline(self):
            raise TimeoutError("pipe")

    async def fake_get():
        return Flaky()

    monkeypatch.setattr(rl, "_get_redis", fake_get)
    rule = RateLimitRule(key="t:redis-hit", limit=1, window_seconds=30)
    await check_rate_limit(rule)
    with pytest.raises(HTTPException):
        await check_rate_limit(rule)


@pytest.mark.asyncio
async def test_redis_status_error_falls_back(monkeypatch):
    import app.core.rate_limit as rl

    class Flaky:
        async def zremrangebyscore(self, *a, **k):
            raise TimeoutError("zrem timeout")

        async def zcard(self, *a, **k):
            return 0

    async def fake_get():
        return Flaky()

    monkeypatch.setattr(rl, "_get_redis", fake_get)
    rule = RateLimitRule(key="t:redis-status", limit=1, window_seconds=30)
    await assert_under_rate_limit(rule)
    await record_rate_limit_hit(rule)
    with pytest.raises(HTTPException):
        await assert_under_rate_limit(rule)


@pytest.mark.asyncio
async def test_redis_get_connect_and_hit_success_paths(monkeypatch):
    """Exercise Redis success path (status + hit) without a real Redis."""
    import app.core.rate_limit as rl

    reset_memory_store_for_tests()
    rl._redis_client = None
    rl._redis_failed = False

    class Pipe:
        def zadd(self, *a, **k):
            return self

        def expire(self, *a, **k):
            return self

        async def execute(self):
            return [1, True]

    class OkRedis:
        def __init__(self):
            self._count = 0

        async def ping(self):
            return True

        async def zremrangebyscore(self, *a, **k):
            return 0

        async def zcard(self, key):
            return self._count

        async def zrange(self, *a, **k):
            return []

        def pipeline(self):
            self._count += 1
            return Pipe()

    client = OkRedis()

    async def fake_get():
        return client

    monkeypatch.setattr(rl, "_get_redis", fake_get)
    rule = RateLimitRule(key="t:redis-ok", limit=2, window_seconds=60)
    await check_rate_limit(rule)
    await check_rate_limit(rule)
    with pytest.raises(HTTPException):
        await check_rate_limit(rule)
