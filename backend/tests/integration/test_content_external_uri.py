"""Integration: external URI attach SSRF and schemes (Phase 2)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core.content_service import attach_external_uri


def _v():
    return SimpleNamespace(
        id="x",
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
        media_type=None,
    )


@pytest.mark.integration
async def test_content_external_uri_allows_s3_and_rejects_metadata():
    v = _v()
    await attach_external_uri(v, "s3://data-lake/loans/2026-q2/", asset_type="dataset")
    assert v.content_kind == "external_uri"
    v2 = _v()
    with pytest.raises(ValueError):
        await attach_external_uri(v2, "http://169.254.169.254/", asset_type="dataset")
    v3 = _v()
    with pytest.raises(ValueError):
        await attach_external_uri(v3, "gopher://x/", asset_type="dataset")
