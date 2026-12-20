"""Unit tests for custody policy resolution and quota messaging."""
from __future__ import annotations

import pytest

from app.core.custody import (
    CUSTODY_MODES,
    CustodyModeError,
    CustodyQuotaExceeded,
    expand_tiered,
    indicator_state,
    normalize_custody_mode,
    read_custody_override,
    resolve_custody_mode,
    sign_checksum,
    verify_checksum_signature,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("custody", "custody"),
        ("REFERENCE", "reference"),
        (" Tiered ", "tiered"),
    ],
)
def test_normalize_custody_mode(raw, expected):
    assert normalize_custody_mode(raw) == expected


def test_normalize_custody_mode_rejects_unknown():
    with pytest.raises(CustodyModeError):
        normalize_custody_mode("shadow")


@pytest.mark.parametrize(
    "asset_type,expected",
    [
        ("model", "custody"),
        ("models", "custody"),
        ("dataset", "custody"),
        ("module", "custody"),
        ("artifact", "custody"),
        ("prompt", "reference"),
        ("application", "reference"),
        ("tool", "reference"),
        ("tools", "reference"),
        ("unknown-type", "reference"),
    ],
)
def test_expand_tiered_by_asset_type(asset_type, expected):
    assert expand_tiered(asset_type) == expected


@pytest.mark.parametrize(
    "org_mode,override,asset_type,expected,reason_substr",
    [
        ("custody", None, "prompt", "custody", "explicit"),
        ("reference", None, "model", "reference", "explicit"),
        ("tiered", None, "model", "custody", "tiered→custody"),
        ("tiered", None, "prompt", "reference", "tiered→reference"),
        ("tiered", "custody", "prompt", "custody", "explicit"),
        ("tiered", "reference", "model", "reference", "explicit"),
        ("custody", "reference", "model", "reference", "explicit"),
        ("reference", "custody", "tool", "custody", "explicit"),
        ("reference", "tiered", "dataset", "custody", "tiered→custody"),
        (None, None, "artifact", "custody", "tiered→custody"),  # settings default tiered
    ],
)
def test_resolve_every_combination(org_mode, override, asset_type, expected, reason_substr):
    decision = resolve_custody_mode(
        org_mode=org_mode,
        asset_type=asset_type,
        override=override,
        settings_default="tiered",
    )
    assert decision.effective == expected
    assert reason_substr in decision.reason
    assert decision.org_mode in CUSTODY_MODES


def test_read_override_prefers_request_then_version_then_asset():
    class Ver:
        metadata_ = {"custody_mode": "reference"}

    class Asset:
        governance_attestation = {"custody_mode": "custody"}

    assert read_custody_override(request_mode="tiered", version=Ver(), asset=Asset()) == "tiered"
    assert read_custody_override(version=Ver(), asset=Asset()) == "reference"
    assert read_custody_override(asset=Asset()) == "custody"
    assert read_custody_override() is None


def test_quota_exceeded_names_shortfall():
    err = CustodyQuotaExceeded(
        max_bytes=1000,
        used_bytes=800,
        required_bytes=500,
        shortfall_bytes=300,
    )
    assert "max=1000" in str(err)
    assert "used=800" in str(err)
    assert "required=500" in str(err)
    assert "shortfall=300" in str(err)


def test_indicator_states():
    class V:
        def __init__(self, **kw):
            self.content_kind = kw.get("content_kind", "none")
            self.storage_path = kw.get("storage_path")
            self.metadata_ = kw.get("metadata_")

    assert indicator_state(V(content_kind="uploaded", storage_path="k"))["state"] == "custody"
    assert indicator_state(V(content_kind="external_uri"))["state"] == "reference"
    assert (
        indicator_state(
            V(content_kind="none", metadata_={"custody": {"retrieval_status": "downloading"}})
        )["state"]
        == "retrieving"
    )


def test_hub_ed25519_sign_roundtrip(monkeypatch, tmp_path):
    from app.core import custody as custody_mod
    from app.core import signing as signing_mod
    from app.core.config import Settings, get_settings

    key_path = tmp_path / "hub_signing.pem"
    monkeypatch.setenv("HUB_SIGNING_KEY_PATH", str(key_path))
    get_settings.cache_clear()
    signing_mod.reset_hub_keys_for_tests()
    monkeypatch.setattr(
        custody_mod,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            secret_key="unit-test-secret-must-not-be-used-for-signing",
            hub_signing_key_path=str(key_path),
            hub_signing_key_b64url=None,
            hub_public_key_b64url=None,
            hub_signing_kid=None,
        ),
    )
    monkeypatch.setattr(signing_mod, "get_settings", custody_mod.get_settings)
    signing_mod.reset_hub_keys_for_tests()

    sig, kid = sign_checksum("abc123")
    assert kid.startswith("hub-dev-")
    assert kid != "hub-hmac-v1"
    assert verify_checksum_signature("abc123", sig)
    assert not verify_checksum_signature("abc123", "dG90YWxseS1pbnZhbGlk")


def test_read_custody_override_prefers_column():
    class V:
        custody_mode = "reference"
        metadata_ = {"custody_mode": "custody"}

    assert read_custody_override(version=V()) == "reference"
