"""Password change and password reset revoke every earlier access token (S1).

Before this fix both handlers only rewrote the password hash: a stolen token kept
working for its full lifetime after the owner changed or reset the password.
"""
from __future__ import annotations

import hashlib
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response
from starlette.requests import Request

from app.api import auth_api
from app.core import token_revocation
from app.core.auth import create_access_token, decode_access_token, hash_password
from app.models import Role
from app.schemas.auth_schema import PasswordChangeRequest, ResetPasswordRequest

USER_ID = "11111111-1111-1111-1111-111111111111"
OTHER_ID = "22222222-2222-2222-2222-222222222222"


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


@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()

    async def _get():
        return fake

    monkeypatch.setattr(token_revocation, "_get_redis", _get)
    return fake


@pytest.fixture(autouse=True)
def _quiet_side_effects(monkeypatch):
    async def _noop(*_a, **_k):
        return None

    monkeypatch.setattr(auth_api, "record_audit_event", _noop)
    monkeypatch.setattr(auth_api, "check_rate_limit", _noop)
    monkeypatch.setattr(auth_api.settings, "bcrypt_rounds", 4)


def _payload(token: str) -> dict:
    payload = decode_access_token(token)
    assert payload is not None
    return payload


def _request(cookie: str | None = None) -> Request:
    headers = []
    if cookie is not None:
        headers.append((b"cookie", f"auth_token={cookie}".encode()))
    return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})


class FakeDB:
    """Answers the three queries reset_password makes, in order."""

    def __init__(self, results: list) -> None:
        self._results = list(results)

    async def execute(self, _stmt):
        value = self._results.pop(0) if self._results else None
        return SimpleNamespace(scalar_one_or_none=lambda: value)

    async def flush(self):
        return None


def _user(password: str = "old-password-1"):
    return SimpleNamespace(
        id=USER_ID, role=Role.ADMIN, hashed_password=hash_password(password), is_active=True
    )


async def test_user_cutoff_rejects_earlier_tokens_only(redis):
    before = _payload(create_access_token(sub=USER_ID, role="admin"))
    other = _payload(create_access_token(sub=OTHER_ID, role="admin"))
    cutoff = await token_revocation.revoke_user_tokens(USER_ID)
    after = _payload(create_access_token(sub=USER_ID, role="admin", issued_after_ms=cutoff))

    assert await token_revocation.is_access_token_revoked(before) is True
    assert await token_revocation.is_access_token_revoked(other) is False
    assert await token_revocation.is_access_token_revoked(after) is False
    assert after["iat_ms"] > cutoff
    ttl = redis.ttls[f"auth:user-revoked-before:{USER_ID}"]
    assert ttl >= auth_api.settings.access_token_expire_minutes * 60


async def test_token_without_iat_ms_in_cutoff_second_is_rejected(redis):
    cutoff = await token_revocation.revoke_user_tokens(USER_ID)
    legacy = {"sub": USER_ID, "jti": "legacy", "iat": cutoff // 1000, "exp": time.time() + 60}
    assert await token_revocation.is_access_token_revoked(legacy) is True


async def test_change_password_revokes_old_tokens_and_keeps_the_acting_session(redis):
    user = _user()
    old_a = create_access_token(sub=USER_ID, role="admin")
    old_b = create_access_token(sub=USER_ID, role="admin")
    response = Response()

    out = await auth_api.change_password(
        PasswordChangeRequest(current_password="old-password-1", new_password="new-password-2"),
        _request(cookie=old_a),
        response,
        db=FakeDB([]),
        current_user=user,
    )

    assert await token_revocation.is_access_token_revoked(_payload(old_a)) is True
    assert await token_revocation.is_access_token_revoked(_payload(old_b)) is True
    fresh = out["access_token"]
    assert await token_revocation.is_access_token_revoked(_payload(fresh)) is False
    assert f"auth_token={fresh}" in response.headers.get("set-cookie", "")


async def test_change_password_with_bearer_does_not_set_cookie(redis):
    response = Response()
    out = await auth_api.change_password(
        PasswordChangeRequest(current_password="old-password-1", new_password="new-password-2"),
        _request(),
        response,
        db=FakeDB([]),
        current_user=_user(),
    )
    assert out["access_token"]
    assert "set-cookie" not in response.headers


async def test_change_password_fails_closed_when_revocation_unavailable(monkeypatch):
    async def down():
        raise token_revocation.TokenRevocationUnavailable("down")

    monkeypatch.setattr(token_revocation, "_get_redis", down)
    with pytest.raises(HTTPException) as err:
        await auth_api.change_password(
            PasswordChangeRequest(current_password="old-password-1", new_password="new-password-2"),
            _request(),
            Response(),
            db=FakeDB([]),
            current_user=_user(),
        )
    assert err.value.status_code == 503


async def test_reset_password_revokes_every_token(redis):
    user = _user()
    old = create_access_token(sub=USER_ID, role="admin")
    raw = "r" * 32
    row = SimpleNamespace(
        user_id=USER_ID,
        token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )

    out = await auth_api.reset_password(
        ResetPasswordRequest(token=raw, new_password="new-password-2"),
        _request(),
        db=FakeDB([row, user, None]),
    )

    assert out == {"status": "ok"}
    assert await token_revocation.is_access_token_revoked(_payload(old)) is True
