"""Presigned-URL endpoints for the local-filesystem storage backend.

S3 and Azure answer presigned URLs themselves. A filesystem store has no server
of its own, so the API serves the URLs that
:class:`~app.core.storage.filesystem.FilesystemBackend` signs:

* ``GET  /storage/filesystem/object`` streams an object (single ``Range`` supported);
* ``PUT  /storage/filesystem/object`` stores the request body under the key.

There is no user session on these routes: the HMAC signature in the query is the
credential, exactly as SigV4 is for S3. It binds the HTTP method, the key and the
expiry, so a download URL cannot upload, an upload URL cannot download, and no
URL reaches another key. The routes answer 404 unless a filesystem store is
configured (``FILESYSTEM_ROOT``).
"""
from __future__ import annotations

import anyio
from anyio.from_thread import run as run_from_thread
from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import Response, StreamingResponse

from app.api.errors import raise_problem
from app.core.config import settings
from app.core.content_service import parse_bytes_range
from app.core.storage.base import StorageObjectNotFoundError
from app.core.storage.filesystem import (
    PRESIGNED_OBJECT_PATH,
    FilesystemBackend,
    PresignedUrlError,
    verify_presigned_request,
)
from app.core.storage.registry import get_storage_backend
from app.core.unit_of_work import CommitBeforeResponseRoute

router = APIRouter(
    prefix="",
    tags=["storage"],
    route_class=CommitBeforeResponseRoute,
)


def _filesystem_backend() -> FilesystemBackend:
    if not (settings.filesystem_root or "").strip():
        raise_problem(
            status_code=404,
            code="storage.filesystem_not_configured",
            detail="This Hub does not use the filesystem storage backend",
        )
    backend = get_storage_backend("filesystem")
    assert isinstance(backend, FilesystemBackend)
    return backend


def _verify(method: str, key: str, expires: int, signature: str) -> None:
    try:
        verify_presigned_request(method, key, expires, signature)
    except PresignedUrlError as exc:
        raise_problem(
            status_code=403,
            code=f"storage.presigned_url_{exc.reason}",
            detail=str(exc),
        )


class _BodyLengthMismatch(Exception):
    """The body ended before, or ran past, its declared ``Content-Length``."""


class _RequestBodyReader:
    """Synchronous ``read(n)`` over the ASGI body, for use in a worker thread.

    With a declared length it raises before end-of-stream is reported when the
    body is short or long, so the backend aborts the write and nothing (in
    particular no truncated replacement of an existing object) becomes visible.
    """

    def __init__(self, request: Request, expected: int | None) -> None:
        self._stream = request.stream().__aiter__()
        self._buffer = bytearray()
        self._done = False
        self._expected = expected
        self._received = 0

    async def _next(self) -> bytes | None:
        try:
            return await self._stream.__anext__()
        except StopAsyncIteration:
            return None

    def read(self, size: int = -1) -> bytes:
        want = size if size is not None and size > 0 else 1024 * 1024
        while len(self._buffer) < want and not self._done:
            chunk = run_from_thread(self._next)
            if chunk is None:
                self._done = True
                if self._expected is not None and self._received != self._expected:
                    raise _BodyLengthMismatch(
                        f"received {self._received} bytes but Content-Length was {self._expected}"
                    )
            elif chunk:
                self._received += len(chunk)
                if self._expected is not None and self._received > self._expected:
                    raise _BodyLengthMismatch(f"body is longer than Content-Length {self._expected}")
                self._buffer.extend(chunk)
        out = bytes(self._buffer[:want])
        del self._buffer[:want]
        return out


@router.get(PRESIGNED_OBJECT_PATH, summary="Download through a filesystem presigned URL")
def presigned_get(
    key: str = Query(..., max_length=4096),
    expires: int = Query(...),
    signature: str = Query(..., max_length=128),
    range_header: str | None = Header(default=None, alias="Range"),
):
    """Stream an object named by a presigned GET URL (filesystem backend only)."""
    backend = _filesystem_backend()
    _verify("GET", key, expires, signature)
    try:
        size, etag = backend.stat_object(key)
    except StorageObjectNotFoundError:
        raise_problem(status_code=404, code="storage.object_not_found", detail="Object not found")
    try:
        span = parse_bytes_range(range_header, size)
    except ValueError as exc:
        raise_problem(
            status_code=416,
            code="content.range_unsatisfiable",
            detail=str(exc),
            headers={"Content-Range": f"bytes */{size}"},
        )
    headers = {"Accept-Ranges": "bytes"}
    if etag:
        headers["ETag"] = etag if etag.startswith("W/") else f'"{etag}"'
    if span is None:
        start, length, status_code = 0, size, 200
    else:
        start, end = span
        length = end - start + 1
        status_code = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(length)
    chunks = backend.iter_object_chunks(key, chunk_size=1024 * 1024, offset=start, length=length)
    return StreamingResponse(
        chunks,
        status_code=status_code,
        media_type="application/octet-stream",
        headers=headers,
    )


@router.put(PRESIGNED_OBJECT_PATH, summary="Upload through a filesystem presigned URL")
async def presigned_put(
    request: Request,
    key: str = Query(..., max_length=4096),
    expires: int = Query(...),
    signature: str = Query(..., max_length=128),
    content_type: str | None = Header(default=None, alias="Content-Type"),
    content_length: int | None = Header(default=None, alias="Content-Length"),
):
    """Store the request body under the key of a presigned PUT URL (filesystem backend only).

    The write is atomic: a client that disconnects part way leaves no object.
    When ``Content-Length`` is sent the free-space reserve is checked before any
    byte is written.
    """
    backend = _filesystem_backend()
    _verify("PUT", key, expires, signature)
    if content_length is not None:
        if content_length < 0:
            raise_problem(status_code=400, code="storage.invalid_content_length", detail="Invalid Content-Length")
        backend.check_free_space(content_length)
    reader = _RequestBodyReader(request, content_length)
    try:
        await anyio.to_thread.run_sync(
            lambda: backend.put_object_streaming(
                key,
                reader,  # type: ignore[arg-type]
                content_type=content_type or "application/octet-stream",
            )
        )
    except _BodyLengthMismatch as exc:
        raise_problem(status_code=400, code="storage.incomplete_body", detail=str(exc))
    _size, etag = backend.stat_object(key)
    headers = {"ETag": etag if (etag or "").startswith("W/") else f'"{etag}"'}
    return Response(status_code=200, headers=headers)
