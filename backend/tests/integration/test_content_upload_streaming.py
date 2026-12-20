"""Integration: content service against MinIO (Phase 2)."""
from __future__ import annotations

import hashlib
import io
import os
import resource
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.content_service import (
    attach_external_uri,
    attach_uploaded,
    commit_presigned_upload,
    detach,
    presign_upload,
    verify,
)
from app.core.database import AsyncSessionLocal
from app.core.storage import put_object, remove_object, stat_object
from app.models.model_asset import ModelAsset, ModelVersion


def _minio_configured() -> bool:
    return bool(settings.minio_endpoint and settings.minio_access_key)


@pytest.fixture
def require_minio():
    if not _minio_configured():
        pytest.skip("MinIO settings required")
    # Prefer host-published port when tests run outside compose.
    if settings.minio_endpoint in {"minio:9000", "seaweedfs:9000", "localhost:9000"}:
        # Leave as-is; callers may override MINIO_ENDPOINT=localhost:9010
        pass


class _ZeroStream(io.RawIOBase):
    """File-like that yields ``total`` zero bytes without allocating them."""

    def __init__(self, total: int):
        self._remaining = total

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if self._remaining <= 0:
            return b""
        n = self._remaining if size is None or size < 0 else min(size, self._remaining)
        self._remaining -= n
        return b"\0" * n


@pytest.mark.integration
async def test_content_upload_streaming_250mib_flat_memory(require_minio):
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")
    size = 250 * 1024 * 1024
    rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    async with AsyncSessionLocal() as db:
        asset = ModelAsset(
            name=f"stream-{uuid.uuid4().hex[:8]}",
            tags=[],
            approval_status="approved",
            export_controlled=False,
            is_public=False,
        )
        db.add(asset)
        await db.flush()
        version = ModelVersion(model_id=asset.id, version="1.0")
        db.add(version)
        await db.flush()
        stream = _ZeroStream(size)
        result = await attach_uploaded(
            db,
            version,
            stream,
            org_id=None,
            asset_type="model",
            asset_id=asset.id,
            filename="big.bin",
            content_length=size,
        )
        await db.commit()
        assert result.file_size == size
        assert result.checksum_sha256
        hasher = hashlib.sha256()
        left = size
        chunk = 8 * 1024 * 1024
        while left:
            n = min(chunk, left)
            hasher.update(b"\0" * n)
            left -= n
        assert result.checksum_sha256 == hasher.hexdigest()
        key = version.storage_path
    rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    growth = abs(rss_after - rss_before)
    # Linux reports KiB; macOS reports bytes.
    import sys

    growth_bytes = growth if sys.platform == "darwin" else growth * 1024
    assert growth_bytes < 80 * 1024 * 1024, f"RSS grew by {growth_bytes} bytes"
    if key:
        remove_object(key)


@pytest.mark.integration
async def test_content_external_uri_ssrf(require_minio):
    v = SimpleNamespace(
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
    with pytest.raises(ValueError):
        await attach_external_uri(
            v, "http://169.254.169.254/latest/meta-data/", asset_type="model"
        )


@pytest.mark.integration
async def test_content_presign_commit_roundtrip(require_minio):
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")
    payload = b"presign-payload-" + uuid.uuid4().bytes
    async with AsyncSessionLocal() as db:
        asset = ModelAsset(
            name=f"presign-{uuid.uuid4().hex[:8]}",
            tags=[],
            approval_status="approved",
            export_controlled=False,
            is_public=False,
        )
        db.add(asset)
        await db.flush()
        version = ModelVersion(model_id=asset.id, version="1.0")
        db.add(version)
        await db.flush()
        pending = await presign_upload(
            version, "p.bin", asset_type="model", asset_id=asset.id
        )
        put_object(pending.object_key, io.BytesIO(payload), len(payload))
        digest = hashlib.sha256(payload).hexdigest()
        await commit_presigned_upload(
            db,
            version,
            org_id=None,
            object_key=pending.object_key,
            checksum_sha256=digest,
            expected_size=len(payload),
        )
        await db.commit()
        assert version.content_kind == "uploaded"
        assert version.file_size == len(payload)
        size, _ = stat_object(pending.object_key)
        assert size == len(payload)
        vr = await verify(db, version, asset_type="model", asset_id=asset.id)
        assert vr.ok
        remove_object(pending.object_key)
