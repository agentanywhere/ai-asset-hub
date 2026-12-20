"""Unit tests for app.core.auth (password hashing, JWT, API key)."""
import pytest
from app.core.auth import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    hash_api_key,
    verify_api_key_prefix,
)
from app.core.config import get_settings


def test_hash_password():
    h = hash_password("secret")
    assert h.startswith("$2")
    assert len(h) > 20


def test_verify_password_match():
    h = hash_password("secret")
    assert verify_password("secret", h) is True


def test_verify_password_wrong():
    h = hash_password("secret")
    assert verify_password("wrong", h) is False


def test_password_truncated_over_72_bytes():
    long_pass = "a" * 100
    h = hash_password(long_pass)
    assert verify_password(long_pass[:72], h) is True


def test_create_and_decode_access_token():
    token = create_access_token(sub="user-123", role="admin")
    assert isinstance(token, str)
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "user-123"
    assert payload["role"] == "admin"
    assert "exp" in payload
    assert "iat" in payload
    assert payload["jti"]


def test_access_tokens_have_unique_jtis():
    first = decode_access_token(create_access_token(sub="user-123", role="admin"))
    second = decode_access_token(create_access_token(sub="user-123", role="admin"))
    assert first is not None and second is not None
    assert first["jti"] != second["jti"]


def test_decode_access_token_invalid():
    assert decode_access_token("bad.token.here") is None
    assert decode_access_token("") is None


def test_hash_api_key_deterministic():
    a = hash_api_key("ahub_abc123")
    b = hash_api_key("ahub_abc123")
    assert a == b
    assert len(a) == 64  # sha256 hex


def test_hash_api_key_different():
    a = hash_api_key("ahub_abc")
    b = hash_api_key("ahub_xyz")
    assert a != b


def test_verify_api_key_prefix():
    settings = get_settings()
    prefix = settings.api_key_prefix.lower()
    assert verify_api_key_prefix(f"{prefix}abc") is True
    assert verify_api_key_prefix(f"  {prefix}abc") is True
    assert verify_api_key_prefix("other_abc") is False
