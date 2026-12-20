"""Custody retrieval from servers that compress their responses.

The digest the Hub signs must be of the file itself, so retrieval asks for the
uncompressed bytes and refuses a source that compresses them anyway.
"""
from __future__ import annotations

import gzip
import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.core import custody as custody_mod
from app.core import signing as signing_mod
from app.core.config import Settings
from app.core.custody import probe_uri_size, update_version_custody_meta, verify_checksum_signature
from app.workers import retrieval as retrieval_mod
from app.workers.retrieval import (
    RetrievalError,
    _scratch_path,
    _start_scratch,
    run_retrieval_for_version,
)

PAYLOAD = b"".join(b"line %d of a compressible file\n" % i for i in range(400))
ETAG = '"one-revision"'


class _Source:
    """What the test server does, and the GET requests it has seen."""

    def __init__(self) -> None:
        self.compress = "never"  # never | negotiated | always
        self.ranges = True
        self.gets: list[str | None] = []
        self.url = ""


class _MemoryBackend:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object_streaming(self, object_key, data, **_kwargs):
        body = data.read()
        self.objects[object_key] = body
        return len(body), hashlib.sha256(body).hexdigest()

    def remove_object(self, object_key):
        self.objects.pop(object_key, None)


@pytest.fixture
def source():
    state = _Source()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def _respond(self) -> bytes:
            accepted = self.headers.get("Accept-Encoding", "")
            compress = state.compress == "always" or (
                state.compress == "negotiated" and "gzip" in accepted
            )
            data = gzip.compress(PAYLOAD) if compress else PAYLOAD
            start = 0
            range_header = self.headers.get("Range")
            if range_header and state.ranges:
                start = int(range_header.removeprefix("bytes=").rstrip("-"))
            if start >= len(data):
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return b""
            self.send_response(206 if start else 200)
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
            self.send_header("ETag", ETAG)
            if compress:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            return data[start:]

        def do_HEAD(self):  # noqa: N802
            self._respond()

        def do_GET(self):  # noqa: N802
            state.gets.append(self.headers.get("Range"))
            self.wfile.write(self._respond())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_address[1]}/file.txt"
    yield state
    server.shutdown()
    server.server_close()


@pytest.fixture
def backend(monkeypatch, tmp_path):
    """Loopback allowed, storage in memory, scratch and signing key in tmp_path."""
    settings = Settings(
        _env_file=None,
        secret_key="unit-test-secret-must-not-be-used-for-signing",
        hub_signing_key_path=str(tmp_path / "hub_signing.pem"),
        hub_signing_key_b64url=None,
        hub_public_key_b64url=None,
        hub_signing_kid=None,
    )
    for module in (custody_mod, retrieval_mod, signing_mod):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    for module in (custody_mod, retrieval_mod):
        monkeypatch.setattr(module, "validate_outbound_url", lambda url, **_kwargs: url)
    monkeypatch.setattr(retrieval_mod.tempfile, "gettempdir", lambda: str(tmp_path))
    store = _MemoryBackend()
    monkeypatch.setattr(retrieval_mod, "resolve_storage_backend", lambda _version: store)
    signing_mod.reset_hub_keys_for_tests()
    yield store
    signing_mod.reset_hub_keys_for_tests()


async def _ingest(source: _Source, *, scratch: bytes | None = None):
    """Probe the size and retrieve, as an ingest without a declared size does."""
    version = SimpleNamespace(id="version-1", metadata_={}, content_kind="none")
    update_version_custody_meta(
        version, source_uri=source.url, expected_size=await probe_uri_size(source.url)
    )
    if scratch is not None:
        path = _scratch_path(version.id)
        _start_scratch(path, source.url, httpx.Headers({"ETag": ETAG}))
        path.write_bytes(scratch)
    result = await run_retrieval_for_version(AsyncMock(), version, asset_type="model")
    return version, result


def _assert_holds_the_file(backend: _MemoryBackend, version, result) -> None:
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    assert backend.objects == {result.storage_path: PAYLOAD}
    assert result.checksum_sha256 == version.checksum_sha256 == digest
    assert result.file_size == version.file_size == len(PAYLOAD)
    assert verify_checksum_signature(digest, result.signature_b64)


@pytest.mark.parametrize("compress", ["never", "negotiated"])
async def test_stores_and_signs_the_file_itself(source, backend, compress):
    source.compress = compress
    version, result = await _ingest(source)
    _assert_holds_the_file(backend, version, result)
    assert not result.resumed


@pytest.mark.parametrize("compress", ["never", "negotiated"])
async def test_resume_continues_the_file_itself(source, backend, compress):
    source.compress = compress
    version, result = await _ingest(source, scratch=PAYLOAD[:1000])
    _assert_holds_the_file(backend, version, result)
    assert result.resumed
    assert source.gets == ["bytes=1000-"]


async def test_resume_restarts_when_the_server_ignores_range(source, backend):
    source.compress = "negotiated"
    source.ranges = False
    version, result = await _ingest(source, scratch=b"x" * 1000)
    _assert_holds_the_file(backend, version, result)
    assert not result.resumed


@pytest.mark.parametrize("extra", [0, 500])
async def test_scratch_with_nothing_left_to_fetch_is_discarded(source, backend, extra):
    """A Range past the end is HTTP 416, which no retry would ever get past."""
    version, result = await _ingest(source, scratch=b"x" * (len(PAYLOAD) + extra))
    _assert_holds_the_file(backend, version, result)
    assert source.gets == [None]


@pytest.mark.parametrize("scratch", [None, PAYLOAD[:20]])
async def test_refuses_a_server_that_compresses_anyway(source, backend, scratch):
    source.compress = "always"
    with pytest.raises(RetrievalError, match="Content-Encoding: gzip"):
        await _ingest(source, scratch=scratch)
    assert backend.objects == {}


async def test_probe_does_not_report_a_compressed_size(source, backend):
    source.compress = "always"
    assert await probe_uri_size(source.url) is None
    source.compress = "negotiated"
    assert await probe_uri_size(source.url) == len(PAYLOAD)
