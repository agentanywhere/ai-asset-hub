"""Unit tests for unsubstituted $(IDENTIFIER) stripping on Settings."""

from __future__ import annotations

import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.env_placeholders import (
    AZURE_PLACEHOLDER_RE,
    get_placeholder_fallbacks,
    reset_placeholder_fallbacks_for_tests,
)


@pytest.fixture(autouse=True)
def _reset_placeholders():
    reset_placeholder_fallbacks_for_tests()
    get_settings.cache_clear()
    yield
    reset_placeholder_fallbacks_for_tests()
    get_settings.cache_clear()


def _base(**overrides) -> Settings:
    data = dict(
        secret_key="prod-secret-key-not-default",
        database_url="postgresql+asyncpg://aihub:aihub@db:5432/aihub",
        _env_file=None,
    )
    data.update(overrides)
    return Settings(**data)


def test_placeholder_regex_is_wholly_identifier_only():
    assert AZURE_PLACEHOLDER_RE.match("$(MINIO_SSE_KMS_ENABLED)")
    assert AZURE_PLACEHOLDER_RE.match("$(DEFAULT_STORAGE_BACKEND)")
    assert not AZURE_PLACEHOLDER_RE.match("$(minio_sse_kms_enabled)")  # lowercase
    assert not AZURE_PLACEHOLDER_RE.match("prefix$(NAME)")
    assert not AZURE_PLACEHOLDER_RE.match("$(NAME)suffix")
    assert not AZURE_PLACEHOLDER_RE.match("pass$word")
    assert not AZURE_PLACEHOLDER_RE.match("$(HAS SPACE)")


def test_bool_placeholder_applies_default_with_warning(caplog):
    """Regression: before the fix, this raised ValidationError (bool_parsing)."""
    with caplog.at_level(logging.WARNING, logger="app.core.env_placeholders"):
        s = _base(minio_sse_kms_enabled="$(MINIO_SSE_KMS_ENABLED)")
    assert s.minio_sse_kms_enabled is False
    assert any("MINIO_SSE_KMS_ENABLED" in r.message for r in caplog.records)
    names = {f.name for f in get_placeholder_fallbacks()}
    assert "MINIO_SSE_KMS_ENABLED" in names


def test_str_placeholder_applies_default():
    s = _base(default_storage_backend="$(DEFAULT_STORAGE_BACKEND)")
    assert s.default_storage_backend == "s3"


def test_optional_str_placeholder_becomes_none():
    s = _base(openai_api_key="$(OPENAI_API_KEY)")
    assert s.openai_api_key is None


def test_int_placeholder_applies_default():
    s = _base(access_token_expire_minutes="$(ACCESS_TOKEN_EXPIRE_MINUTES)")
    assert s.access_token_expire_minutes == 60


def test_empty_string_treated_as_absent_for_bool():
    s = _base(minio_sse_kms_enabled="  ")
    assert s.minio_sse_kms_enabled is False


def test_dollar_inside_legitimate_value_preserved():
    s = _base(admin_password="pa$$word-not-a-macro")
    assert s.admin_password == "pa$$word-not-a-macro"


def test_required_secret_key_placeholder_refuses():
    with pytest.raises(ValidationError, match="SECRET_KEY") as ei:
        _base(secret_key="$(SECRET_KEY)")
    assert "unsubstituted" in str(ei.value)


def test_required_database_url_placeholder_refuses():
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        _base(database_url="$(DATABASE_URL)")


def test_required_empty_secret_key_refuses():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        _base(secret_key="")


def test_custody_mode_placeholder_falls_back_to_tiered():
    s = _base(default_custody_mode="$(DEFAULT_CUSTODY_MODE)")
    assert s.default_custody_mode == "tiered"


def test_before_fix_bool_would_have_been_validation_error():
    """Document the pre-fix failure mode for the report (still true without strip)."""
    # Simulate raw pydantic bool parsing without our strip helper.
    from pydantic import BaseModel

    class Tiny(BaseModel):
        minio_sse_kms_enabled: bool = False

    with pytest.raises(ValidationError, match="bool_parsing") as ei:
        Tiny(minio_sse_kms_enabled="$(MINIO_SSE_KMS_ENABLED)")
    assert "bool_parsing" in str(ei.value)
