"""Live Postgres + MinIO: verification must FAIL for the three edge fixtures.

JSON shape alone is not enough. A verification feature never observed failing
has not been tested.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.core.content_service import verify
from app.core.database import AsyncSessionLocal
from app.core import storage as storage_mod


pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _version_ns(data: dict, **overrides) -> SimpleNamespace:
    payload = dict(data["version"])
    payload.update(overrides)
    # Product dispatch uses content_kind == "uploaded" for object storage.
    if payload.get("content_kind") == "storage":
        payload["content_kind"] = "uploaded"
    return SimpleNamespace(**payload)


@pytest.fixture
def minio_ready(monkeypatch):
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")
    # Host-side pytest talks to published object-store ports, not the compose DNS name.
    endpoint = settings.minio_endpoint
    if endpoint in {"minio:9000", "seaweedfs:9000", "localhost:9010"}:
        monkeypatch.setattr(settings, "minio_endpoint", os.environ.get("MINIO_ENDPOINT", "localhost:19110"))
    try:
        storage_mod.ensure_bucket()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"MinIO required: {exc}")


@pytest.mark.asyncio
async def test_live_broken_artifact_ref_verify_fails(minio_ready):
    d = _load("broken_artifact_ref.json")
    version = _version_ns(d, artifact_id=f"art-missing-{uuid.uuid4()}")
    async with AsyncSessionLocal() as db:
        result = await verify(db, version, asset_type="model", asset_id="fixture-broken-ref")
        await db.commit()
    assert result.ok is False
    assert "artifact" in result.detail.lower() or "missing" in result.detail.lower()


@pytest.mark.asyncio
async def test_live_unreachable_external_uri_verify_fails(minio_ready):
    d = _load("unreachable_external_uri.json")
    # RFC 5737 TEST-NET may be rejected by the SSRF guard as private, or fail to connect.
    # Either way verify must return ok=False.
    version = _version_ns(d)
    async with AsyncSessionLocal() as db:
        result = await verify(db, version, asset_type="model", asset_id="fixture-unreachable")
        await db.commit()
    assert result.ok is False
    detail = result.detail.lower()
    assert any(
        tok in detail
        for tok in ("connect", "timeout", "network", "refused", "error", "failed", "blocked", "private", "unreachable")
    )


@pytest.mark.asyncio
async def test_live_mismatched_checksum_verify_fails(minio_ready):
    import io

    d = _load("mismatched_checksum.json")
    key = f"models/fixture-bad-checksum-{uuid.uuid4().hex}/weights.bin"
    payload = b"real model weights for checksum mismatch fixture"
    storage_mod.put_object(key, io.BytesIO(payload), len(payload), content_type="application/octet-stream")
    try:
        version = _version_ns(
            d,
            storage_path=key,
            checksum_sha256="0" * 64,
            file_size=len(payload),
        )
        async with AsyncSessionLocal() as db:
            result = await verify(db, version, asset_type="model", asset_id="fixture-bad-checksum")
            await db.commit()
        assert result.ok is False
        assert result.checksum_match is False
        assert "checksum" in result.detail.lower() or "mismatch" in result.detail.lower()
        assert hashlib.sha256(payload).hexdigest() != "0" * 64
    finally:
        try:
            storage_mod.remove_object(key)
        except Exception:  # noqa: BLE001
            pass
