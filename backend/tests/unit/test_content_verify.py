"""Unit tests for content verify results (Phase 2)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.content_service import verify


def _version(**kwargs):
    base = dict(
        id="vid-1",
        content_kind="none",
        storage_path=None,
        external_uri=None,
        artifact_id=None,
        inline_content=None,
        endpoint_url=None,
        checksum_sha256=None,
        checksum_verified_at=None,
        file_size=None,
        content_type=None,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


@pytest.mark.asyncio
async def test_verify_none_and_inline():
    db = AsyncMock()
    with patch("app.core.content_service.record_audit_event", new_callable=AsyncMock):
        r1 = await verify(db, _version(content_kind="none"))
        r2 = await verify(db, _version(content_kind="inline", inline_content="x"))
    assert r1.ok and r2.ok


@pytest.mark.asyncio
async def test_verify_uploaded_checksum_mismatch_is_failed_result():
    v = _version(
        content_kind="uploaded",
        storage_path="k",
        checksum_sha256="expected",
    )
    db = AsyncMock()
    backend = MagicMock()
    backend.stat_object.return_value = (3, "etag")
    backend.iter_object_chunks.return_value = [b"abc"]
    with (
        patch("app.core.content_service._backend_for_version", return_value=backend),
        patch("app.core.content_service.record_audit_event", new_callable=AsyncMock),
    ):
        r = await verify(db, v)
    assert r.ok is False
    assert r.checksum_match is False
    assert "mismatch" in r.detail


@pytest.mark.asyncio
async def test_verify_missing_object():
    v = _version(content_kind="uploaded", storage_path="gone")
    db = AsyncMock()
    backend = MagicMock()
    backend.stat_object.side_effect = FileNotFoundError("gone")
    with (
        patch("app.core.content_service._backend_for_version", return_value=backend),
        patch("app.core.content_service.record_audit_event", new_callable=AsyncMock),
    ):
        r = await verify(db, v)
    assert r.ok is False
    assert "missing" in r.detail


@pytest.mark.asyncio
async def test_verify_external_unreachable():
    v = _version(content_kind="external_uri", external_uri="https://example.invalid/x")
    db = AsyncMock()
    with (
        patch(
            "app.core.content_service.fetch_validated_url",
            new_callable=AsyncMock,
            side_effect=RuntimeError("dns"),
        ),
        patch("app.core.content_service.record_audit_event", new_callable=AsyncMock),
    ):
        r = await verify(db, v)
    assert r.ok is False
    assert "unreachable" in r.detail
