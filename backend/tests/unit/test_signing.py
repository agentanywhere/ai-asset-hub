"""Unit tests for Hub Ed25519 signing identity (R3)."""

from __future__ import annotations

import ast
import base64
import logging

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core import signing as signing_mod
from app.core.config import Settings, get_settings
from app.core.signing import (
    configured_kid,
    generated_kid,
    get_hub_keys,
    load_or_generate_hub_keys,
    read_env_value,
    reset_hub_keys_for_tests,
    sign_message,
)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _fresh_settings(**kwargs) -> Settings:
    return Settings(_env_file=None, **kwargs)


@pytest.fixture(autouse=True)
def _isolate_signing(monkeypatch, tmp_path):
    key_path = tmp_path / "hub_signing_ed25519.pem"
    monkeypatch.setenv("HUB_SIGNING_KEY_PATH", str(key_path))
    for name in (
        "HUB_SIGNING_KEY_B64URL",
        "HUB_PUBLIC_KEY_B64URL",
        "HUB_SIGNING_KID",
    ):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    reset_hub_keys_for_tests()
    yield
    reset_hub_keys_for_tests()
    get_settings.cache_clear()


def test_read_env_treats_azure_placeholder_as_unset():
    assert read_env_value("$(HUB_SIGNING_KEY_B64URL)") is None
    assert read_env_value("  ") is None
    assert read_env_value(None) is None
    assert read_env_value("real-value") == "real-value"


def test_configured_key_used_and_kid_reflects_name(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    sk_der = key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pk_der = key.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    settings = _fresh_settings(
        hub_signing_key_b64url=_b64url(sk_der),
        hub_public_key_b64url=_b64url(pk_der),
        hub_signing_kid="prod-2026",
        hub_signing_key_path=str(tmp_path / "unused.pem"),
    )
    monkeypatch.setattr(signing_mod, "get_settings", lambda: settings)
    reset_hub_keys_for_tests()

    keys = get_hub_keys()
    assert keys.from_env is True
    assert keys.kid == "hub-prod-2026"
    sig, kid = sign_message(b"hello")
    assert kid == "hub-prod-2026"
    assert sig


def test_absent_key_generates_persists_and_survives_restart(tmp_path, monkeypatch):
    key_path = tmp_path / "persist.pem"
    settings = _fresh_settings(
        hub_signing_key_b64url=None,
        hub_public_key_b64url=None,
        hub_signing_kid=None,
        hub_signing_key_path=str(key_path),
    )
    monkeypatch.setattr(signing_mod, "get_settings", lambda: settings)
    reset_hub_keys_for_tests()

    first = load_or_generate_hub_keys()
    assert key_path.is_file()
    assert first.kid.startswith("hub-dev-")
    assert first.from_env is False

    reset_hub_keys_for_tests()
    second = load_or_generate_hub_keys()
    assert second.kid == first.kid
    assert second.public_key_b64url == first.public_key_b64url


def test_corrupt_env_key_logs_and_falls_back(tmp_path, monkeypatch, caplog):
    key_path = tmp_path / "fallback.pem"
    settings = _fresh_settings(
        hub_signing_key_b64url="not-valid-base64!!!",
        hub_public_key_b64url="also-bogus",
        hub_signing_kid="ignored",
        hub_signing_key_path=str(key_path),
    )
    monkeypatch.setattr(signing_mod, "get_settings", lambda: settings)
    reset_hub_keys_for_tests()

    with caplog.at_level(logging.WARNING, logger="app.core.signing"):
        keys = load_or_generate_hub_keys()
    assert any("falling back" in r.message for r in caplog.records)
    assert keys.from_env is False
    assert keys.kid.startswith("hub-dev-")
    assert key_path.is_file()


def test_unsubstituted_placeholder_counts_as_unset(tmp_path, monkeypatch):
    key_path = tmp_path / "gen.pem"
    settings = _fresh_settings(
        hub_signing_key_b64url="$(HUB_SIGNING_KEY_B64URL)",
        hub_public_key_b64url="$(HUB_PUBLIC_KEY_B64URL)",
        hub_signing_kid="$(HUB_SIGNING_KID)",
        hub_signing_key_path=str(key_path),
    )
    monkeypatch.setattr(signing_mod, "get_settings", lambda: settings)
    reset_hub_keys_for_tests()
    keys = load_or_generate_hub_keys()
    assert keys.from_env is False
    assert keys.kid.startswith("hub-dev-")


def test_empty_library_value_counts_as_unset(tmp_path, monkeypatch):
    """Empty environment values must not look configured."""
    key_path = tmp_path / "gen.pem"
    settings = _fresh_settings(
        hub_signing_key_b64url="",
        hub_public_key_b64url="",
        hub_signing_kid="",
        hub_signing_key_path=str(key_path),
    )
    monkeypatch.setattr(signing_mod, "get_settings", lambda: settings)
    reset_hub_keys_for_tests()
    keys = load_or_generate_hub_keys()
    assert keys.from_env is False
    assert keys.kid.startswith("hub-dev-")


def test_documented_openssl_keygen_round_trips_via_loader(tmp_path, monkeypatch):
    """Prove the docs/DOCKER.md OpenSSL+python3 key procedure against the app loader."""
    import shutil
    import subprocess

    if shutil.which("openssl") is None:
        pytest.skip("openssl not on PATH")
    pem = tmp_path / "hub_signing_private.pem"
    gen = subprocess.run(
        ["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(pem)],
        check=False,
        capture_output=True,
        text=True,
    )
    if gen.returncode != 0:
        pytest.skip(f"openssl ED25519 unavailable: {gen.stderr.strip()}")

    b64url_py = (
        "import base64,sys; "
        "print(base64.urlsafe_b64encode(sys.stdin.buffer.read()).rstrip(b'=').decode())"
    )
    sk = subprocess.check_output(
        f"openssl pkey -in {pem} -outform DER | python3 -c {b64url_py!r}",
        shell=True,
        text=True,
    ).strip()
    pk = subprocess.check_output(
        f"openssl pkey -in {pem} -pubout -outform DER | python3 -c {b64url_py!r}",
        shell=True,
        text=True,
    ).strip()
    assert sk and pk
    assert "+" not in sk and "/" not in sk
    assert "+" not in pk and "/" not in pk

    settings = _fresh_settings(
        hub_signing_key_b64url=sk,
        hub_public_key_b64url=pk,
        hub_signing_kid="docs-roundtrip",
        hub_signing_key_path=str(tmp_path / "unused.pem"),
    )
    monkeypatch.setattr(signing_mod, "get_settings", lambda: settings)
    reset_hub_keys_for_tests()
    keys = get_hub_keys()
    assert keys.from_env is True
    assert keys.kid == "hub-docs-roundtrip"
    sig, kid = sign_message(b"docs-roundtrip")
    assert kid == "hub-docs-roundtrip"
    assert sig


def test_hmac_path_must_not_return_from_custody_signing():
    """Regression guard: custody signing must never emit the old HMAC kid."""
    import ast
    from pathlib import Path

    from app.core import custody

    src = Path(custody.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    hmac_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and node.attr in {"new", "compare_digest"}
        and isinstance(node.value, ast.Name)
        and node.value.id == "hmac"
    ]
    assert not hmac_calls, "custody module must not call hmac.*"
    assert "import hmac" not in src
    assert "HUB_HMAC" not in src
    assert not hasattr(custody, "HUB_HMAC_SIGNING_KEY_ID")
    assert not hasattr(custody, "verify_hub_hmac")

    _, kid = custody.sign_checksum("deadbeef")
    assert kid != "hub-hmac-v1"
    assert not kid.startswith("hub-hmac")
    assert kid.startswith("hub-")


def test_kid_helpers_distinguish_configured_vs_generated():
    assert configured_kid("ops", public_key_b64url="abc") == "hub-ops"
    assert configured_kid("hub-ops", public_key_b64url="abc") == "hub-ops"
    gen = generated_kid("abc")
    assert gen.startswith("hub-dev-")
    assert len(gen) == len("hub-dev-") + 12
