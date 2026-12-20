"""A resumed custody download only ever continues the same file.

Joining bytes of two addresses or two revisions would pass the size check and get
the Hub's signature, so every doubtful case must start again from zero.
"""
from __future__ import annotations

import hashlib
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.custody import update_version_custody_meta, verify_checksum_signature
from app.workers import retrieval as retrieval_mod
from app.workers.retrieval import RetrievalError, _scratch_path, run_retrieval_for_version
from tests.unit.test_retrieval_compression import backend  # noqa: F401

SIZE = 12_000
CUT = 5_000
OLD = b"o" * SIZE
NEW = b"n" * SIZE
MODIFIED = "Mon, 14 Dec 2026 10:00:00 GMT"
LATER = "Tue, 15 Dec 2026 10:00:00 GMT"


class _Server:
    """Serves ``files`` with ``headers``; ``cut`` breaks the next transfers off."""

    def __init__(self) -> None:
        self.base = ""
        self.files = {"/a": OLD, "/b": NEW}
        self.headers: dict[str, str] = {"ETag": '"v1"'}
        self.cut = False
        self.ignore_if_range = False
        self.content_range: str | None = None
        self.requests: list[tuple[str | None, str | None]] = []


@pytest.fixture
def server():
    state = _Server()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def do_GET(self):  # noqa: N802
            data = state.files[self.path]
            range_header, if_range = self.headers.get("Range"), self.headers.get("If-Range")
            state.requests.append((range_header, if_range))
            current = {state.headers.get("ETag"), state.headers.get("Last-Modified")}
            start = 0
            if range_header and (state.ignore_if_range or if_range is None or if_range in current):
                start = int(re.fullmatch(r"bytes=(\d+)-", range_header).group(1))
            if start and start >= len(data):
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = data[start:]
            self.send_response(206 if start else 200)
            if start:
                whole = f"bytes {start}-{len(data) - 1}/{len(data)}"
                self.send_header("Content-Range", state.content_range or whole)
            for name, value in state.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[: CUT - start] if state.cut else body)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    state.base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield state
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(autouse=True)
def _small_chunks(backend):  # noqa: F811
    # With the 8 MiB default nothing this small reaches the disk before a break.
    retrieval_mod.get_settings().retrieval_worker_chunk_size_bytes = 500


async def _retrieve(server: _Server, path: str = "/a", *, expected_size: int | None = SIZE):
    version = SimpleNamespace(id="version-1", metadata_={}, content_kind="none")
    update_version_custody_meta(version, source_uri=server.base + path, expected_size=expected_size)
    return await run_retrieval_for_version(AsyncMock(), version, asset_type="model")


async def _break_off(server: _Server, path: str = "/a") -> None:
    server.cut = True
    with pytest.raises(RetrievalError, match="Source download failed"):
        await _retrieve(server, path)
    server.cut = False
    assert _scratch_path("version-1").stat().st_size == CUT
    server.requests.clear()


def _assert_signed(backend, result, data: bytes) -> None:  # noqa: F811
    digest = hashlib.sha256(data).hexdigest()
    assert backend.objects == {result.storage_path: data}
    assert result.checksum_sha256 == digest
    assert verify_checksum_signature(digest, result.signature_b64)
    # Nothing is left behind, neither bytes, record nor lock.
    assert list(_scratch_path("version-1").parent.iterdir()) == []


@pytest.mark.parametrize(
    "headers,validator",
    [
        ({"ETag": '"v1"'}, '"v1"'),
        ({"ETag": '"v1"', "Last-Modified": MODIFIED}, '"v1"'),
        ({"Last-Modified": MODIFIED}, MODIFIED),
    ],
)
@pytest.mark.parametrize("expected_size", [SIZE, None])
async def test_resumes_the_same_file(server, backend, headers, validator, expected_size):  # noqa: F811
    server.headers = headers
    await _break_off(server)
    result = await _retrieve(server, expected_size=expected_size)
    assert result.resumed
    assert server.requests == [(f"bytes={CUT}-", validator)]
    _assert_signed(backend, result, OLD)


async def test_a_different_address_starts_again(server, backend):  # noqa: F811
    await _break_off(server, "/a")
    result = await _retrieve(server, "/b")
    assert not result.resumed
    assert server.requests == [(None, None)]
    _assert_signed(backend, result, NEW)


@pytest.mark.parametrize("ignore_if_range", [False, True])
@pytest.mark.parametrize(
    "before,after",
    [
        ({"ETag": '"v1"'}, {"ETag": '"v2"'}),
        ({"ETag": '"v1"'}, {}),
        ({"Last-Modified": MODIFIED}, {"Last-Modified": LATER}),
    ],
)
async def test_a_changed_source_starts_again(server, backend, before, after, ignore_if_range):  # noqa: F811
    server.headers = before
    await _break_off(server)
    server.files["/a"] = NEW
    server.headers = after
    server.ignore_if_range = ignore_if_range
    result = await _retrieve(server)
    assert not result.resumed
    _assert_signed(backend, result, NEW)


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"ETag": 'W/"v1"'},
        {"ETag": 'W/"v1"', "Last-Modified": MODIFIED},
        # Not strong: the file could change again within the same second.
        {"Last-Modified": "Fri, 01 Jan 2100 00:00:00 GMT"},
    ],
)
async def test_without_a_strong_validator_starts_again(server, backend, headers):  # noqa: F811
    server.headers = headers
    await _break_off(server)
    server.files["/a"] = NEW
    result = await _retrieve(server)
    assert not result.resumed
    assert server.requests == [(None, None)]
    _assert_signed(backend, result, NEW)


@pytest.mark.parametrize(
    "content_range",
    [
        f"bytes {CUT - 1}-{SIZE - 1}/{SIZE}",
        f"bytes {CUT}-{SIZE}/{SIZE + 1}",
        f"bytes {CUT}-{SIZE - 1}/*",
        "nonsense",
    ],
)
@pytest.mark.parametrize("expected_size", [SIZE, None])
async def test_a_wrong_content_range_starts_again(server, backend, content_range, expected_size):  # noqa: F811
    await _break_off(server)
    server.content_range = content_range
    result = await _retrieve(server, expected_size=expected_size)
    assert not result.resumed
    assert server.requests == [(f"bytes={CUT}-", '"v1"'), (None, None)]
    _assert_signed(backend, result, OLD)


@pytest.mark.parametrize("record", [None, "", "{", "[]", '{"validator": 1}'])
async def test_a_partial_file_without_a_usable_record_is_discarded(server, backend, record):  # noqa: F811
    """Older versions left partial files that do not say where they came from."""
    scratch = _scratch_path("version-1")
    scratch.write_bytes(NEW[:CUT])
    if record is not None:
        retrieval_mod._record_path(scratch).write_text(record)
    result = await _retrieve(server)
    assert not result.resumed
    assert server.requests == [(None, None)]
    _assert_signed(backend, result, OLD)


async def test_a_range_past_the_end_starts_again(server, backend):  # noqa: F811
    await _break_off(server)
    server.files["/a"] = NEW[: CUT - 1]
    server.ignore_if_range = True
    result = await _retrieve(server, expected_size=None)
    assert not result.resumed
    _assert_signed(backend, result, NEW[: CUT - 1])


async def test_a_second_retrieval_does_not_touch_a_partial_file_in_use(server, backend):  # noqa: F811
    await _break_off(server)
    scratch = _scratch_path("version-1")
    backend.objects["custody/model/version-1/blob"] = b"written by the first retrieval"
    with retrieval_mod._exclusive_scratch(scratch):
        with pytest.raises(RetrievalError, match="already being retrieved"):
            await _retrieve(server, "/b")
    assert server.requests == []
    assert scratch.read_bytes() == OLD[:CUT]
    assert backend.objects == {"custody/model/version-1/blob": b"written by the first retrieval"}
    backend.objects.clear()
    _assert_signed(backend, await _retrieve(server), OLD)
