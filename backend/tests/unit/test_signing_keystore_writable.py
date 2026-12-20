"""Startup keystore writability for generated Hub signing keys."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.startup_checks import assert_hub_signing_keystore_writable


def test_unwritable_keystore_directory_refuses(tmp_path):
    locked = tmp_path / "rootish"
    locked.mkdir()
    locked.chmod(0o555)
    key_path = locked / "hub_signing_ed25519.pem"
    settings = Settings(
        _env_file=None,
        testing=False,
        secret_key="prod-secret-key-not-default",
        database_url="postgresql+asyncpg://aihub:aihub@db:5432/aihub",
        hub_signing_key_b64url=None,
        hub_public_key_b64url=None,
        hub_signing_key_path=str(key_path),
    )
    try:
        with pytest.raises(RuntimeError, match="not writable") as ei:
            assert_hub_signing_keystore_writable(settings)
        assert str(locked) in str(ei.value)
        assert "docs/DOCKER.md" in str(ei.value)
    finally:
        locked.chmod(0o755)


def test_configured_env_keys_skip_writability_check(tmp_path):
    locked = tmp_path / "ignored"
    locked.mkdir()
    locked.chmod(0o555)
    settings = Settings(
        _env_file=None,
        testing=False,
        secret_key="prod-secret-key-not-default",
        database_url="postgresql+asyncpg://aihub:aihub@db:5432/aihub",
        hub_signing_key_b64url="configured-private",
        hub_public_key_b64url="configured-public",
        hub_signing_key_path=str(locked / "unused.pem"),
    )
    try:
        assert_hub_signing_keystore_writable(settings)
    finally:
        locked.chmod(0o755)


def test_writable_keystore_passes(tmp_path):
    key_path = tmp_path / "ok" / "hub.pem"
    settings = Settings(
        _env_file=None,
        testing=False,
        secret_key="prod-secret-key-not-default",
        database_url="postgresql+asyncpg://aihub:aihub@db:5432/aihub",
        hub_signing_key_path=str(key_path),
    )
    assert_hub_signing_keystore_writable(settings)
    assert (tmp_path / "ok").is_dir()
