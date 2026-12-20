"""Integration tests for custody ingest and the retrieval worker."""
from __future__ import annotations

import hashlib
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from app.core.config import get_settings
from app.core.custody import (
    custody_object_key,
    get_version_custody_meta,
    plan_uri_ingest,
    update_version_custody_meta,
)
from app.core.database import AsyncSessionLocal
from app.core.storage.base import StorageObjectNotFoundError
from app.core.storage.registry import get_storage_backend
from app.models.model_asset import ModelAsset, ModelVersion
from app.models.organization import Organization
from app.workers.retrieval import _scratch_path, _start_scratch, run_retrieval_for_version
from tests.integration.helpers import admin_headers

pytestmark = pytest.mark.integration


_ETAG = '"one-revision"'


class _PayloadHandler(BaseHTTPRequestHandler):
    payload: bytes = b""

    def log_message(self, format, *args):  # noqa: A003
        return

    def do_HEAD(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()

    def do_GET(self):  # noqa: N802
        data = self.payload
        start = 0
        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            start_s, _, _ = range_hdr.split("=", 1)[1].partition("-")
            if start_s.isdigit():
                start = int(start_s)
        body = data[start:]
        status = 206 if start > 0 else 200
        self.send_response(status)
        self.send_header("ETag", _ETAG)
        if start > 0:
            self.send_header(
                "Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}"
            )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def http_blob_server(monkeypatch):
    """Serve a known payload on loopback; bypass SSRF loopback block for this host only."""
    monkeypatch.setenv("URL_GUARD_ALLOW_PRIVATE", "true")
    get_settings.cache_clear()

    from app.core import url_guard
    from app.core import custody as custody_mod
    from app.workers import retrieval as retrieval_mod

    real_validate = url_guard.validate_outbound_url

    def allow_test_loopback(url, **kwargs):
        if str(url).startswith("http://127.0.0.1:"):
            return str(url).strip()
        return real_validate(url, **kwargs)

    monkeypatch.setattr(url_guard, "validate_outbound_url", allow_test_loopback)
    monkeypatch.setattr(custody_mod, "validate_outbound_url", allow_test_loopback)
    monkeypatch.setattr(retrieval_mod, "validate_outbound_url", allow_test_loopback)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _PayloadHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _host, port = server.server_address

    def configure(payload: bytes) -> str:
        _PayloadHandler.payload = payload
        return f"http://127.0.0.1:{port}/blob.bin"

    yield configure
    server.shutdown()
    get_settings.cache_clear()


async def _org_and_headers(client, mode: str, *, max_bytes: int | None = None):
    from app.core.config import settings

    if settings.edition != "enterprise":
        pytest.skip("Custody org fixtures require enterprise organizations API")
    admin_h = await admin_headers(client)
    slug = f"cust-{mode}-{uuid.uuid4().hex[:8]}"
    created = await client.post(
        "/api/v1/enterprise/organizations",
        headers=admin_h,
        json={"name": f"Custody {mode} {slug}", "slug": slug},
    )
    assert created.status_code == 201, created.text
    org_id = created.json()["id"]

    if max_bytes is not None:
        patched = await client.patch(
            f"/api/v1/enterprise/organizations/{org_id}",
            headers=admin_h,
            json={"max_artifact_storage_bytes": max_bytes},
        )
        assert patched.status_code == 200, patched.text

    email = f"cust-{mode}-{uuid.uuid4().hex[:8]}@example.com"
    pwd = "test-password-12345678"
    reg = await client.post(
        "/api/v1/auth/register",
        headers=admin_h,
        json={"email": email, "password": pwd, "role": "editor"},
    )
    assert reg.status_code == 201, reg.text
    user_id = reg.json()["id"]
    assign = await client.patch(
        f"/api/v1/enterprise/users/{user_id}",
        headers=admin_h,
        json={"organization_id": org_id},
    )
    assert assign.status_code == 200, assign.text

    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        assert org is not None
        org.default_custody_mode = mode
        if max_bytes is not None:
            org.max_artifact_storage_bytes = max_bytes
        await db.commit()

    login = await client.post(
        "/api/v1/auth/login", data={"username": email, "password": pwd}
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    return org_id, headers


async def _model_version(client, headers) -> tuple[str, str]:
    name = f"cust-model-{uuid.uuid4().hex[:8]}"
    created = await client.post(
        "/api/v1/models",
        headers=headers,
        json={"name": name, "description": "custody"},
    )
    assert created.status_code == 201, created.text
    mid = created.json()["id"]
    ver = await client.post(
        f"/api/v1/models/{mid}/versions",
        headers=headers,
        json={"version": "1.0.0"},
    )
    assert ver.status_code == 201, ver.text
    return mid, ver.json()["id"]


@pytest.mark.asyncio
async def test_custody_org_uri_ingest_holds_bytes(client, http_blob_server):
    _org_id, headers = await _org_and_headers(client, "custody")
    payload = b"custody-bytes-" + b"x" * 2048
    digest = hashlib.sha256(payload).hexdigest()
    url = http_blob_server(payload)
    mid, vid = await _model_version(client, headers)

    attached = await client.post(
        f"/api/v1/models/{mid}/versions/{vid}/content/external-uri",
        headers=headers,
        json={
            "uri": url,
            "checksum_sha256": digest,
            "size_bytes": len(payload),
        },
    )
    assert attached.status_code == 200, attached.text
    body = attached.json()
    assert body["content_kind"] == "uploaded"
    assert body["storage_path"] == custody_object_key("model", vid)
    assert body["checksum_sha256"] == digest
    assert body["checksum_verified_at"]
    assert body["external_uri"] is None
    meta = body.get("metadata") or {}
    custody = meta.get("custody") or {}
    assert custody.get("retrieval_status") == "ready"
    assert custody.get("signature_b64")
    assert custody.get("signing_key_id")

    backend = get_storage_backend()
    size, _ = backend.stat_object(body["storage_path"])
    assert size == len(payload)


@pytest.mark.asyncio
async def test_reference_org_uri_ingest_stores_pointer_only(client):
    _org_id, headers = await _org_and_headers(client, "reference")
    mid, vid = await _model_version(client, headers)
    uri = "s3://bucket/reference-only.bin"

    attached = await client.post(
        f"/api/v1/models/{mid}/versions/{vid}/content/external-uri",
        headers=headers,
        json={"uri": uri},
    )
    assert attached.status_code == 200, attached.text
    body = attached.json()
    assert body["content_kind"] == "external_uri"
    assert body["external_uri"] == uri
    assert body["storage_path"] is None
    object_key = custody_object_key("model", vid)
    backend = get_storage_backend()
    with pytest.raises((StorageObjectNotFoundError, FileNotFoundError)):
        backend.stat_object(object_key)


@pytest.mark.asyncio
async def test_quota_exhaustion_refuses_before_bytes_move(client, http_blob_server, monkeypatch):
    _org_id, headers = await _org_and_headers(client, "custody", max_bytes=100)
    payload = b"y" * 500
    url = http_blob_server(payload)
    mid, vid = await _model_version(client, headers)

    gets = {"n": 0}
    original = _PayloadHandler.do_GET

    def counting(self):
        gets["n"] += 1
        return original(self)

    monkeypatch.setattr(_PayloadHandler, "do_GET", counting)

    refused = await client.post(
        f"/api/v1/models/{mid}/versions/{vid}/content/external-uri",
        headers=headers,
        json={"uri": url, "size_bytes": len(payload)},
    )
    assert refused.status_code == 403, refused.text
    detail = refused.json()["detail"]
    assert detail["code"] == "custody.quota_exceeded"
    assert "shortfall=" in detail["detail"]
    assert "max=100" in detail["detail"]
    assert gets["n"] == 0


@pytest.mark.asyncio
async def test_retrieval_resume_after_interrupt(client, http_blob_server):
    org_id, headers = await _org_and_headers(client, "custody")
    payload = b"Z" * 20_000
    digest = hashlib.sha256(payload).hexdigest()
    url = http_blob_server(payload)
    mid, vid = await _model_version(client, headers)

    async with AsyncSessionLocal() as db:
        ver = await db.get(ModelVersion, vid)
        asset = await db.get(ModelAsset, mid)
        org = await db.get(Organization, org_id)
        plan = await plan_uri_ingest(
            db,
            organization_id=org_id,
            org=org,
            asset=asset,
            version=ver,
            uri=url,
            asset_type="model",
            declared_size=len(payload),
            checksum=digest,
        )
        assert plan.run_retrieval
        # Simulate a mid-download scratch left by a prior crash.
        scratch = _scratch_path(vid)
        _start_scratch(scratch, url, httpx.Headers({"ETag": _ETAG}))
        scratch.write_bytes(payload[:1500])
        update_version_custody_meta(
            ver,
            retrieval_status="pending",
            bytes_received=1500,
            object_key=plan.object_key,
            source_uri=url,
            expected_sha256=digest,
            expected_size=len(payload),
        )
        await db.commit()

    async with AsyncSessionLocal() as db:
        ver = await db.get(ModelVersion, vid)
        result = await run_retrieval_for_version(
            db, ver, asset_type="model", source_uri=url
        )
        await db.commit()
        assert result.checksum_sha256 == digest
        assert result.file_size == len(payload)
        assert result.resumed is True
        ver2 = await db.get(ModelVersion, vid)
        assert ver2.content_kind == "uploaded"
        assert ver2.storage_path == custody_object_key("model", vid)

    async with AsyncSessionLocal() as db:
        ver = await db.get(ModelVersion, vid)
        again = await run_retrieval_for_version(
            db, ver, asset_type="model", source_uri=url
        )
        await db.commit()
        assert again.skipped_idempotent is True


@pytest.mark.asyncio
async def test_checksum_mismatch_leaves_no_partial_object(client, http_blob_server):
    _org_id, headers = await _org_and_headers(client, "custody")
    payload = b"mismatch-payload-bytes"
    url = http_blob_server(payload)
    mid, vid = await _model_version(client, headers)
    object_key = custody_object_key("model", vid)

    bad = await client.post(
        f"/api/v1/models/{mid}/versions/{vid}/content/external-uri",
        headers=headers,
        json={
            "uri": url,
            "checksum_sha256": "0" * 64,
            "size_bytes": len(payload),
        },
    )
    assert bad.status_code == 422, bad.text
    assert bad.json()["detail"]["code"] == "custody.checksum_mismatch"

    backend = get_storage_backend()
    with pytest.raises((StorageObjectNotFoundError, FileNotFoundError)):
        backend.stat_object(object_key)
    assert not _scratch_path(vid).exists()

    async with AsyncSessionLocal() as db:
        ver = await db.get(ModelVersion, vid)
        assert ver is not None
        assert ver.content_kind == "none"
        assert ver.storage_path is None
        # Object removal is the hard guarantee; failure metadata may roll back with the request.
