"""Unit tests for Redis-backed per-token JWT revocation."""
import time

import pytest

from app.core import token_revocation


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def exists(self, key: str) -> int:
        return int(key in self.values)

    async def get(self, key: str):
        return self.values.get(key)

    async def set(self, key: str, value: str, *, ex: int) -> None:
        self.values[key] = value
        self.ttls[key] = ex


@pytest.mark.asyncio
async def test_revoke_one_jti_until_token_expiry(monkeypatch):
    redis = FakeRedis()

    async def fake_get_redis():
        return redis

    monkeypatch.setattr(token_revocation, "_get_redis", fake_get_redis)
    payload = {"jti": "session-one", "exp": time.time() + 90}
    other = {"jti": "session-two", "exp": time.time() + 90}

    assert await token_revocation.is_access_token_revoked(payload) is False
    assert await token_revocation.is_access_token_revoked(other) is False
    assert await token_revocation.revoke_access_token(payload) == "session-one"
    assert await token_revocation.is_access_token_revoked(payload) is True
    assert await token_revocation.is_access_token_revoked(other) is False
    assert 1 <= redis.ttls["auth:revoked:session-one"] <= 90


@pytest.mark.asyncio
async def test_legacy_token_without_jti_is_rejected():
    assert (
        await token_revocation.is_access_token_revoked(
            {"sub": "legacy-user", "exp": time.time() + 60}
        )
        is True
    )


@pytest.mark.asyncio
async def test_revocation_lookup_failure_is_not_converted_to_not_revoked(monkeypatch):
    async def unavailable():
        raise token_revocation.TokenRevocationUnavailable("down")

    monkeypatch.setattr(token_revocation, "_get_redis", unavailable)
    with pytest.raises(token_revocation.TokenRevocationUnavailable):
        await token_revocation.is_access_token_revoked(
            {"jti": "session-one", "exp": time.time() + 60}
        )
