"""Unit tests that use the deterministic fixtures in backend/tests/fixtures/.

Each fixture encodes a content-verification edge case that is otherwise
difficult to reproduce reliably:

  broken_artifact_ref   — artifact_id points to a row that does not exist
  unreachable_external_uri — host is RFC 5737 documentation address (never reachable)
  mismatched_checksum   — checksum_sha256 is all-zeros; will never match real bytes

Tests marked `integration` need DATABASE_URL (Postgres running).  Unit-level
tests in this file run without any infrastructure.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text())


def _version_ns(data: dict) -> SimpleNamespace:
    return SimpleNamespace(**data["version"])


# ---------------------------------------------------------------------------
# Helpers to read fixtures
# ---------------------------------------------------------------------------

class TestFixturesLoadCorrectly:
    def test_broken_artifact_ref_loads(self) -> None:
        d = _load("broken_artifact_ref.json")
        assert d["version"]["content_kind"] == "artifact_ref"
        assert d["version"]["artifact_id"] == "art-does-not-exist-00000000"
        assert d["expected"]["verify_ok"] is False

    def test_unreachable_external_uri_loads(self) -> None:
        d = _load("unreachable_external_uri.json")
        assert d["version"]["content_kind"] == "external_uri"
        assert "192.0.2" in d["version"]["external_uri"]
        assert d["expected"]["verify_ok"] is False

    def test_mismatched_checksum_loads(self) -> None:
        d = _load("mismatched_checksum.json")
        assert d["version"]["content_kind"] == "uploaded"
        assert d["version"]["checksum_sha256"] == "0" * 64
        assert d["expected"]["verify_ok"] is False


# ---------------------------------------------------------------------------
# broken_artifact_ref — verify() must return ok=False when artifact is missing
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_broken_artifact_ref_returns_not_ok() -> None:
    """_verify_artifact_ref must return ok=False when the artifact row is absent."""
    d = _load("broken_artifact_ref.json")
    version = _version_ns(d)

    # Fake DB session: db.get() returns None (artifact row does not exist)
    db = AsyncMock()
    empty = MagicMock()
    empty.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=empty)
    db.get = AsyncMock(return_value=None)

    from app.core.content_service import _verify_artifact_ref
    from app.models import Role

    user = SimpleNamespace(id="u1", organization_id="org-a", role=Role.EDITOR)
    result = await _verify_artifact_ref(db, version, user=user)

    assert result.ok is False, "verify() should fail when artifact row is missing"
    assert "target missing" in result.detail.lower() or "missing" in result.detail.lower()
    db.execute.assert_called_once()


@pytest.mark.asyncio
async def test_broken_artifact_ref_missing_artifact_id_returns_not_ok() -> None:
    """_verify_artifact_ref must return ok=False when artifact_id is None."""
    from app.core.content_service import _verify_artifact_ref

    version = SimpleNamespace(artifact_id=None)
    db = AsyncMock()
    result = await _verify_artifact_ref(db, version)
    assert result.ok is False
    assert "missing" in result.detail.lower()


# ---------------------------------------------------------------------------
# unreachable_external_uri — verify() must time out gracefully, not crash
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_unreachable_external_uri_returns_not_ok() -> None:
    """_verify_external must return ok=False on connection failure, not raise."""
    d = _load("unreachable_external_uri.json")
    version = _version_ns(d)

    import httpx

    async def _raise_connect(*_a, **_kw):
        raise httpx.ConnectError("Connection refused")

    with patch("app.core.content_service.fetch_validated_url", side_effect=_raise_connect):
        from app.core.content_service import _verify_external

        result = await _verify_external(version)

    assert result.ok is False, "verify() should fail gracefully on connection error"
    assert result.detail  # must include a human-readable reason


@pytest.mark.asyncio
async def test_unreachable_external_uri_timeout_returns_not_ok() -> None:
    """_verify_external must return ok=False on timeout, not hang."""
    d = _load("unreachable_external_uri.json")
    version = _version_ns(d)

    import httpx

    async def _raise_timeout(*_a, **_kw):
        raise httpx.TimeoutException("Read timeout")

    with patch("app.core.content_service.fetch_validated_url", side_effect=_raise_timeout):
        from app.core.content_service import _verify_external

        result = await _verify_external(version)

    assert result.ok is False
    assert result.detail


# ---------------------------------------------------------------------------
# mismatched_checksum — verify() must detect tampering (all-zeros checksum)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mismatched_checksum_returns_not_ok() -> None:
    """_verify_uploaded must return ok=False when stored bytes do not match checksum."""
    d = _load("mismatched_checksum.json")
    version = _version_ns(d)

    fake_bytes = b"real model weights here"

    backend = MagicMock()
    backend.stat_object.return_value = (len(fake_bytes), "fake-etag")
    backend.iter_object_chunks.return_value = iter([fake_bytes])
    with patch("app.core.content_service._backend_for_version", return_value=backend):
        from app.core.content_service import _verify_uploaded

        result = await _verify_uploaded(version)

    assert result.ok is False, "verify() should detect checksum mismatch"
    assert "mismatch" in result.detail.lower() or "checksum" in result.detail.lower()
    assert result.checksum_match is False


@pytest.mark.asyncio
async def test_mismatched_checksum_missing_object_returns_not_ok() -> None:
    """_verify_uploaded must return ok=False when the object does not exist in storage."""
    d = _load("mismatched_checksum.json")
    version = _version_ns(d)

    backend = MagicMock()
    backend.stat_object.side_effect = FileNotFoundError("Object not found")
    with patch("app.core.content_service._backend_for_version", return_value=backend):
        from app.core.content_service import _verify_uploaded

        result = await _verify_uploaded(version)

    assert result.ok is False
    assert "missing" in result.detail.lower()
