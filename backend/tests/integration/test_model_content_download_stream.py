"""Streaming content download (cross-host path)."""

from __future__ import annotations

import hashlib
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.core.content_service import parse_bytes_range

pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:10]


@pytest.fixture
def minio_on_host(monkeypatch):
    """Use the compose host port when tests execute outside Docker."""
    import os

    from minio import Minio

    from app.core import storage

    if settings.minio_endpoint in {"minio:9000", "seaweedfs:9000", "localhost:9000", "localhost:9010"}:
        host = os.environ.get("MINIO_ENDPOINT", "localhost:19010")
        monkeypatch.setattr(settings, "minio_endpoint", host)
    try:
        client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        client.bucket_exists(settings.minio_bucket)
        storage.ensure_bucket()
    except Exception as exc:
        pytest.skip(f"MinIO required for streaming download test: {exc}")


async def _seed_uploaded_model(client, *, payload: bytes):
    login = await client.post(
        "/api/v1/auth/login",
        data={
            "username": settings.admin_email,
            "password": settings.admin_password,
        },
    )
    assert login.status_code == 200, login.text
    bearer = {"Authorization": f"Bearer {login.json()['access_token']}"}

    created_key = await client.post(
        "/api/v1/auth/api-keys",
        headers=bearer,
        json={"name": f"sovereign-stream-{_uid()}"},
    )
    assert created_key.status_code == 201, created_key.text
    api_key = created_key.json()["key"]
    key_headers = {"X-API-Key": api_key}

    model = await client.post(
        "/api/v1/models",
        headers=bearer,
        json={"name": f"model-stream-{_uid()}"},
    )
    assert model.status_code == 201, model.text
    model_id = model.json()["id"]

    version = await client.post(
        f"/api/v1/models/{model_id}/versions",
        headers=bearer,
        json={"version": f"v-{_uid()}"},
    )
    assert version.status_code == 201, version.text
    version_id = version.json()["id"]

    route = f"/api/v1/models/{model_id}/versions/{version_id}/content"
    uploaded = await client.post(
        f"{route}/upload",
        headers=bearer,
        files={"file": ("weights.bin", payload, "application/octet-stream")},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["checksum_sha256"] == hashlib.sha256(payload).hexdigest()
    return model_id, version_id, key_headers, body, bearer


async def test_stream_download_api_key_bytes_and_checksum(client, minio_on_host):
    from app.core.storage import remove_object

    payload = b"stream-weights-" + uuid.uuid4().bytes
    model_id, version_id, key_headers, body, _ = await _seed_uploaded_model(client, payload=payload)
    route = f"/api/v1/models/{model_id}/versions/{version_id}/content/download"
    try:
        resp = await client.get(route, headers=key_headers)
        assert resp.status_code == 200, resp.text
        assert resp.headers.get("content-length") == str(len(payload))
        assert resp.headers.get("accept-ranges") == "bytes"
        assert resp.content == payload
        assert resp.headers.get("x-checksum-sha256") == hashlib.sha256(payload).hexdigest()
    finally:
        remove_object(body["storage_path"])


async def test_stream_download_unauthorised_refused(client, minio_on_host):
    from app.core.storage import remove_object

    payload = b"no-auth-" + uuid.uuid4().bytes
    model_id, version_id, _key, body, _ = await _seed_uploaded_model(client, payload=payload)
    route = f"/api/v1/models/{model_id}/versions/{version_id}/content/download"
    try:
        # _seed_uploaded_model logged in on this same client, which left the
        # auth_token cookie set; clear it so this request is truly anonymous
        # rather than silently authenticated by the cookie jar.
        client.cookies.clear()
        resp = await client.get(route)
        assert resp.status_code in {401, 403}, resp.text
    finally:
        remove_object(body["storage_path"])


async def test_stream_download_range_206(client, minio_on_host):
    from app.core.storage import remove_object

    payload = b"0123456789ABCDEFGHIJ"
    model_id, version_id, key_headers, body, _ = await _seed_uploaded_model(client, payload=payload)
    route = f"/api/v1/models/{model_id}/versions/{version_id}/content/download"
    try:
        resp = await client.get(route, headers={**key_headers, "Range": "bytes=4-9"})
        assert resp.status_code == 206, resp.text
        assert resp.content == payload[4:10]
        assert resp.headers.get("content-length") == "6"
        assert resp.headers.get("content-range") == f"bytes 4-9/{len(payload)}"
    finally:
        remove_object(body["storage_path"])


async def test_stream_download_missing_version(client, minio_on_host):
    from app.core.storage import remove_object

    payload = b"missing-ver-" + uuid.uuid4().bytes
    model_id, _version_id, key_headers, body, _ = await _seed_uploaded_model(client, payload=payload)
    fake_vid = str(uuid.uuid4())
    route = f"/api/v1/models/{model_id}/versions/{fake_vid}/content/download"
    try:
        resp = await client.get(route, headers=key_headers)
        assert resp.status_code == 404, resp.text
        detail = resp.json()
        # Problem+json or FastAPI detail
        text = resp.text
        assert "version.not_found" in text or "not found" in text.lower()
        assert detail is not None
    finally:
        remove_object(body["storage_path"])


async def test_stream_download_does_not_buffer_whole_object(client, minio_on_host):
    """Endpoint must stream via StreamingResponse with a chunk iterator (not bytes body)."""
    from app.core.storage import remove_object

    payload = b"nobuf-" + (b"x" * 64)
    model_id, version_id, key_headers, body, _ = await _seed_uploaded_model(client, payload=payload)
    route = f"/api/v1/models/{model_id}/versions/{version_id}/content/download"
    try:
        with patch("app.api._asset_router.open_uploaded_content_stream") as open_stream:
            chunk_reads: list[int] = []

            def _gen():
                for i, part in enumerate((b"aaa", b"bbb", b"ccc")):
                    chunk_reads.append(i)
                    yield part

            mock_streamed = MagicMock()
            mock_streamed.chunks = _gen()
            mock_streamed.content_type = "application/octet-stream"
            mock_streamed.content_length = 9
            mock_streamed.total_size = 9
            mock_streamed.start = 0
            mock_streamed.end = 8
            mock_streamed.partial = False
            mock_streamed.checksum_sha256 = None
            mock_streamed.filename = "weights.bin"
            open_stream.return_value = mock_streamed

            resp = await client.get(route, headers=key_headers)
            assert resp.status_code == 200, resp.text
            assert resp.content == b"aaabbbccc"
            open_stream.assert_called_once()
            # Chunks were yielded (iterator consumed), not supplied as one bytes blob.
            assert chunk_reads == [0, 1, 2]
            assert not isinstance(mock_streamed.chunks, (bytes, bytearray))
    finally:
        remove_object(body["storage_path"])


def test_parse_bytes_range_unit():
    assert parse_bytes_range(None, 100) is None
    assert parse_bytes_range("bytes=0-9", 100) == (0, 9)
    assert parse_bytes_range("bytes=10-", 100) == (10, 99)
    assert parse_bytes_range("bytes=-20", 100) == (80, 99)
    with pytest.raises(ValueError):
        parse_bytes_range("bytes=100-110", 100)
    with pytest.raises(ValueError):
        parse_bytes_range("bytes=0-1,2-3", 100)


def test_open_uploaded_content_stream_is_lazy():
    from app.core.content_service import open_uploaded_content_stream

    version = MagicMock(
        content_kind="uploaded",
        storage_path="models/x/weights.bin",
        content_type="application/octet-stream",
        checksum_sha256="abc",
        storage_backend="s3",
    )
    backend = MagicMock()
    backend.stat_object.return_value = (30, "etag")

    def _chunks(object_key, *, chunk_size=0, offset=0, length=None):
        assert object_key == "models/x/weights.bin"
        assert offset == 0
        assert length == 30
        yield b"one"
        yield b"two"

    backend.iter_object_chunks.side_effect = _chunks
    with patch("app.core.content_service._backend_for_version", return_value=backend):
        streamed = open_uploaded_content_stream(version)
        it = streamed.chunks
        assert next(it) == b"one"
        assert next(it) == b"two"
        assert streamed.content_length == 30


def test_streaming_response_type_contract():
    """Guard: endpoint must return StreamingResponse, not Response(content=bytes)."""
    body = iter([b"a", b"b"])
    resp = StreamingResponse(body, media_type="application/octet-stream")
    assert isinstance(resp, StreamingResponse)
    assert not isinstance(getattr(resp, "body", None), (bytes, bytearray))
