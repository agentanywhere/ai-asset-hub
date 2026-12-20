"""Resumable custody retrieval worker.

Fetches an upstream URI into the organisation's placed storage backend, verifies
checksum, signs, and marks the version ready.

Resumability and idempotency
============================

* **Idempotent completion.** If the version is already ``content_kind=uploaded``
  with ``storage_path`` equal to the deterministic custody key and
  ``checksum_verified_at`` set, a re-run returns success without downloading or
  writing again. Quota is not double-counted because ``file_size`` is unchanged.

* **Deterministic object key.** ``custody/{asset_type}/{version_id}/blob`` so a
  retry never invents a second object.

* **Scratch-file resume.** Bytes are first appended to a local scratch file
  (``{tmpdir}/aihub-retrieval/{version_id}.part``). On retry, if the scratch
  holds the start of the same file, the worker issues ``Range: bytes=<n>-``
  against the source and continues. Only after the scratch is complete and the
  checksum matches does
  the worker stream once into the placed backend via
  :func:`get_storage_backend`.

* **Never two files joined.** A ``.part.json`` record next to the scratch holds the
  source address, the file's size and its strong validator (a strong ETag, or a
  ``Last-Modified`` that qualifies). The worker resumes only for the same address,
  with that validator in ``If-Range``, and only when the answer is for the same
  validator and its ``Content-Range`` starts where the scratch ends. In every other
  case, including a scratch without a record, it starts again from zero. A lock
  file keeps a second retrieval on the same host away from a scratch in use.

* **The file itself, uncompressed.** Every request sends
  ``Accept-Encoding: identity``. A source that answers with a
  ``Content-Encoding`` anyway is refused: its sizes and ranges count compressed
  bytes, and the header does not say whether the file is the body before or after
  decoding, so there is no digest the Hub could safely sign.

* **No partial backend object left behind.** The backend object is written in
  one ``put_object_streaming`` call from the complete scratch. On any failure
  after that write (including checksum mismatch against a declared digest), the
  worker calls ``remove_object`` on the custody key and deletes the scratch.
  Mid-download failures leave only the scratch (not counted in quota); the next
  run resumes it.

* **Checksum mismatch.** Compared against ``expected_sha256`` from ingest (or
  recomputed). On mismatch: delete scratch, ``remove_object`` custody key, clear
  content block fields, set ``retrieval_status=failed``, raise
  :class:`RetrievalChecksumError`.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import os
import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.content_block import validate_content_block_fields
from app.core.custody import (
    IDENTITY_ENCODING_HEADERS,
    CustodyError,
    custody_object_key,
    get_version_custody_meta,
    response_content_encoding,
    sign_checksum,
    update_version_custody_meta,
    utcnow,
)
from app.core.storage.base import StorageObjectNotFoundError
from app.core.storage.placement import resolve_storage_backend
from app.core.url_guard import UrlGuardError, validate_outbound_url

log = logging.getLogger(__name__)


class RetrievalError(CustodyError):
    """Retrieval failed; message is safe to surface to operators."""


class RetrievalChecksumError(RetrievalError):
    """Source or staged bytes did not match the expected checksum."""


@dataclass(frozen=True)
class RetrievalResult:
    storage_path: str
    checksum_sha256: str
    file_size: int
    signature_b64: str
    signing_key_id: str
    resumed: bool
    skipped_idempotent: bool


def _scratch_path(version_id: str) -> Path:
    root = Path(tempfile.gettempdir()) / "aihub-retrieval"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{version_id}.part"


@dataclass(frozen=True)
class _PartialSource:
    """Which file the bytes in a scratch are the start of."""

    uri_sha256: str  # hashed, because an address can carry credentials
    validator: str
    size: int | None


def _record_path(scratch: Path) -> Path:
    return scratch.with_name(f"{scratch.name}.json")


def _discard_scratch(scratch: Path) -> None:
    # Bytes first: a record without bytes is harmless, bytes with a record that is
    # not theirs are not.
    scratch.unlink(missing_ok=True)
    _record_path(scratch).unlink(missing_ok=True)


def _uri_sha256(uri: str) -> str:
    return hashlib.sha256(uri.encode("utf-8")).hexdigest()


def _strong_validator(headers: httpx.Headers) -> str | None:
    """The value ``If-Range`` may carry for this response (RFC 9110, 13.1.5)."""
    etag = headers.get("etag")
    if etag:
        return etag if etag.startswith('"') else None
    modified = headers.get("last-modified")
    if not modified:
        return None
    try:
        age = parsedate_to_datetime(headers["date"]) - parsedate_to_datetime(modified)
    except (KeyError, TypeError, ValueError):
        return None
    # Within the same second the file could change again under the same date.
    return modified if age.total_seconds() >= 1 else None


def _start_scratch(scratch: Path, uri: str, headers: httpx.Headers) -> None:
    """Clear the scratch, and record what it is about to hold if that can be resumed."""
    _discard_scratch(scratch)
    validator = _strong_validator(headers)
    if validator:
        length = headers.get("content-length", "")
        source = _PartialSource(
            uri_sha256=_uri_sha256(uri),
            validator=validator,
            size=int(length) if length.isdigit() else None,
        )
        _record_path(scratch).write_text(json.dumps(asdict(source)), encoding="utf-8")


def _resumable_source(scratch: Path, uri: str, expected_size: int | None) -> _PartialSource | None:
    """The record of a scratch that can be continued from ``uri``, else None."""
    existing = scratch.stat().st_size if scratch.exists() else 0
    if existing == 0 or (expected_size and existing >= expected_size):
        # In the second case a Range past the end would be HTTP 416 on every retry.
        return None
    try:
        source = _PartialSource(**json.loads(_record_path(scratch).read_text(encoding="utf-8")))
    except (OSError, TypeError, ValueError):
        return None
    return source if source.uri_sha256 == _uri_sha256(uri) else None


def _resumed_size(
    response: httpx.Response,
    source: _PartialSource,
    *,
    existing: int,
    expected_size: int | None,
) -> int | None:
    """Size of the whole file if a 206 continues the scratch, else None."""
    # Checked here too, because a server may honour Range and ignore If-Range. A
    # 206 must repeat the ETag but may leave out Last-Modified (RFC 9110, 15.3.7).
    if source.validator.startswith('"'):
        current = response.headers.get("etag")
    else:
        current = response.headers.get("last-modified", source.validator)
    content_range = re.fullmatch(
        r"bytes (\d+)-\d+/(\d+)", response.headers.get("content-range", "").strip()
    )
    if current != source.validator or content_range is None:
        return None
    start, total = int(content_range[1]), int(content_range[2])
    if start != existing or total != (source.size or total) or total != (expected_size or total):
        return None
    return total


@contextmanager
def _exclusive_scratch(scratch: Path) -> Iterator[None]:
    """Keep every other retrieval on this host away from ``scratch``.

    The database row lock on the version already makes requests wait for each other.
    This covers a retrieval that lost its database connection and is still writing.
    """
    lock_path = scratch.with_name(f"{scratch.name}.lock")
    while True:
        lock = lock_path.open("ab")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            raise RetrievalError(
                "This version is already being retrieved; try again when that has finished"
            ) from None
        try:
            if os.path.samestat(os.fstat(lock.fileno()), lock_path.stat()):
                break
        except FileNotFoundError:
            pass
        lock.close()  # The previous holder removed this lock file; take a new one.
    try:
        yield
    finally:
        lock_path.unlink(missing_ok=True)
        lock.close()


def _clear_content_to_none(version: Any) -> None:
    validate_content_block_fields(
        content_kind="none",
        storage_path=None,
        external_uri=None,
        artifact_id=None,
        inline_content=None,
        endpoint_url=None,
    )
    version.content_kind = "none"
    version.storage_path = None
    version.external_uri = None
    if getattr(version, "__tablename__", None) != "artifact_versions":
        version.artifact_id = None
    version.inline_content = None
    version.endpoint_url = None
    version.checksum_sha256 = None
    version.checksum_verified_at = None
    version.file_size = None
    version.content_type = None
    version.media_type = None


def _apply_uploaded(
    version: Any,
    *,
    storage_path: str,
    checksum_sha256: str,
    file_size: int,
    content_type: str | None,
) -> None:
    validate_content_block_fields(
        content_kind="uploaded",
        storage_path=storage_path,
        external_uri=None,
        artifact_id=None,
        inline_content=None,
        endpoint_url=None,
    )
    version.content_kind = "uploaded"
    version.storage_path = storage_path
    version.external_uri = None
    if getattr(version, "__tablename__", None) != "artifact_versions":
        version.artifact_id = None
    version.inline_content = None
    version.endpoint_url = None
    version.checksum_sha256 = checksum_sha256
    version.file_size = file_size
    version.content_type = content_type or "application/octet-stream"
    version.checksum_verified_at = utcnow()
    version.media_type = None


def _backend_for_version(version: Any):
    return resolve_storage_backend(version)


def _remove_backend_object(version: Any, object_key: str) -> None:
    backend = _backend_for_version(version)
    try:
        backend.remove_object(object_key)
    except Exception as e:
        log.warning("Failed to remove custody object %s: %s", object_key, e)


def _sha256_file(path: Path, *, chunk_size: int) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


async def _download_resumable(
    uri: str,
    scratch: Path,
    *,
    chunk_size: int,
    expected_size: int | None,
) -> tuple[int, bool]:
    """Append source bytes into ``scratch``. Returns (total_size, resumed)."""
    settings = get_settings()
    try:
        validate_outbound_url(
            uri,
            allowed_schemes={"http", "https"},
            allow_private=settings.url_guard_allow_private,
        )
    except UrlGuardError as e:
        raise RetrievalError(f"Source URI rejected by URL guard: {e}") from e

    source = _resumable_source(scratch, uri, expected_size)
    timeout = httpx.Timeout(None, connect=30.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        try:
            while True:
                headers = dict(IDENTITY_ENCODING_HEADERS)
                existing = 0
                if source:
                    existing = scratch.stat().st_size
                    headers["Range"] = f"bytes={existing}-"
                    headers["If-Range"] = source.validator
                async with client.stream("GET", uri, headers=headers) as response:
                    if source and response.status_code == 416:
                        source = None
                        continue
                    if response.status_code >= 400:
                        raise RetrievalError(
                            f"Source GET failed with HTTP {response.status_code}"
                        )
                    encoding = response_content_encoding(response.headers)
                    if encoding:
                        raise RetrievalError(
                            f"Source sent a compressed response (Content-Encoding: {encoding}) "
                            "although the Hub asked for the file uncompressed, so its size and "
                            "digest cannot be verified. Use a URL that serves the file as is, "
                            "or upload the file."
                        )
                    if response.status_code == 206:
                        if not source:
                            raise RetrievalError(
                                "Source sent part of the file (HTTP 206) although the Hub "
                                "asked for all of it"
                            )
                        whole_size = _resumed_size(
                            response, source, existing=existing, expected_size=expected_size
                        )
                        if whole_size is None:
                            source = None
                            continue
                        expected_size = whole_size
                    else:
                        # The whole file: a first attempt, a changed file, or a
                        # server without ranges.
                        source = None
                        _start_scratch(scratch, uri, response.headers)
                    with scratch.open("ab" if source else "wb") as out:
                        async for chunk in response.aiter_bytes(chunk_size):
                            out.write(chunk)
                break
        except httpx.HTTPError as e:
            raise RetrievalError(f"Source download failed: {e}") from e

    total = scratch.stat().st_size
    if expected_size is not None and expected_size > 0 and total != expected_size:
        # Incomplete relative to probed size — leave scratch for resume.
        raise RetrievalError(
            f"Download incomplete: received {total} bytes, expected {expected_size}"
        )
    return total, source is not None


def _upload_scratch(
    version: Any,
    scratch: Path,
    object_key: str,
    *,
    chunk_size: int,
    content_type: str | None,
    kms_key_reference: str | None,
) -> tuple[int, str]:
    backend = _backend_for_version(version)
    part = get_settings().retrieval_worker_chunk_size_bytes or chunk_size
    with scratch.open("rb") as fh:
        size, digest = backend.put_object_streaming(
            object_key,
            fh,
            content_type=content_type or "application/octet-stream",
            part_size=part,
            kms_key_reference=kms_key_reference,
        )
    return size, digest


async def run_retrieval_for_version(
    db: AsyncSession,
    version: Any,
    *,
    asset_type: str,
    organization_id: str | None = None,
    kms_key_reference: str | None = None,
    source_uri: str | None = None,
) -> RetrievalResult:
    """Retrieve, verify, sign, and mark ``version`` ready. Idempotent."""
    settings = get_settings()
    chunk_size = int(settings.retrieval_worker_chunk_size_bytes or (8 * 1024 * 1024))
    meta = get_version_custody_meta(version)
    object_key = (
        meta.get("object_key")
        or custody_object_key(asset_type, getattr(version, "id", ""))
    )
    uri = (source_uri or meta.get("source_uri") or getattr(version, "external_uri", None) or "").strip()
    if not uri:
        raise RetrievalError("No source_uri available for retrieval")

    scheme = (urlparse(uri).scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise RetrievalError(
            f"Retrieval worker supports http(s) sources only; got scheme={scheme!r}"
        )

    # Idempotent success path.
    if (
        getattr(version, "content_kind", None) == "uploaded"
        and getattr(version, "storage_path", None) == object_key
        and getattr(version, "checksum_verified_at", None) is not None
        and getattr(version, "checksum_sha256", None)
    ):
        sig = meta.get("signature_b64") or ""
        kid = meta.get("signing_key_id") or HUB_FALLBACK_KEY
        return RetrievalResult(
            storage_path=object_key,
            checksum_sha256=version.checksum_sha256,
            file_size=int(version.file_size or 0),
            signature_b64=sig,
            signing_key_id=kid,
            resumed=False,
            skipped_idempotent=True,
        )

    expected_sha = (meta.get("expected_sha256") or None)
    if expected_sha:
        expected_sha = str(expected_sha).strip().lower()
    expected_size = meta.get("expected_size")
    if expected_size is not None:
        try:
            expected_size = int(expected_size)
        except (TypeError, ValueError):
            expected_size = None

    scratch = _scratch_path(str(getattr(version, "id", "unknown")))
    update_version_custody_meta(
        version,
        retrieval_status="downloading",
        object_key=object_key,
        source_uri=uri,
        error=None,
    )
    await db.flush()

    with _exclusive_scratch(scratch):
        return await _retrieve_into_custody(
            db,
            version,
            uri=uri,
            scratch=scratch,
            object_key=object_key,
            chunk_size=chunk_size,
            expected_sha=expected_sha,
            expected_size=expected_size,
            kms_key_reference=kms_key_reference,
        )


async def _retrieve_into_custody(
    db: AsyncSession,
    version: Any,
    *,
    uri: str,
    scratch: Path,
    object_key: str,
    chunk_size: int,
    expected_sha: str | None,
    expected_size: int | None,
    kms_key_reference: str | None,
) -> RetrievalResult:
    """Download, verify, store and sign, while holding the scratch lock."""
    resumed = False
    try:
        total, resumed = await _download_resumable(
            uri,
            scratch,
            chunk_size=chunk_size,
            expected_size=expected_size,
        )
        update_version_custody_meta(
            version,
            retrieval_status="uploading",
            bytes_received=total,
        )
        await db.flush()

        digest = _sha256_file(scratch, chunk_size=chunk_size)
        if expected_sha and digest != expected_sha:
            raise RetrievalChecksumError(
                f"Checksum mismatch: expected {expected_sha}, got {digest}"
            )

        size, uploaded_digest = _upload_scratch(
            version,
            scratch,
            object_key,
            chunk_size=chunk_size,
            content_type=None,
            kms_key_reference=kms_key_reference,
        )
        if uploaded_digest != digest:
            _remove_backend_object(version, object_key)
            raise RetrievalChecksumError(
                f"Backend digest mismatch: scratch={digest}, backend={uploaded_digest}"
            )

        signature_b64, signing_key_id = sign_checksum(digest)
        _apply_uploaded(
            version,
            storage_path=object_key,
            checksum_sha256=digest,
            file_size=size,
            content_type="application/octet-stream",
        )
        # Modules can also store signature columns when present.
        if hasattr(version, "signature_b64"):
            version.signature_b64 = signature_b64
        if hasattr(version, "signing_key_id"):
            version.signing_key_id = signing_key_id

        update_version_custody_meta(
            version,
            retrieval_status="ready",
            bytes_received=size,
            signature_b64=signature_b64,
            signing_key_id=signing_key_id,
            signed_at=utcnow().isoformat(),
            error=None,
            expected_sha256=digest,
        )
        _discard_scratch(scratch)
        await db.flush()
        return RetrievalResult(
            storage_path=object_key,
            checksum_sha256=digest,
            file_size=size,
            signature_b64=signature_b64,
            signing_key_id=signing_key_id,
            resumed=resumed,
            skipped_idempotent=False,
        )
    except RetrievalChecksumError as e:
        _discard_scratch(scratch)
        _remove_backend_object(version, object_key)
        # Confirm absence for callers/tests.
        backend = _backend_for_version(version)
        try:
            backend.stat_object(object_key)
            # Still present — force another remove.
            backend.remove_object(object_key)
        except StorageObjectNotFoundError:
            pass
        except FileNotFoundError:
            pass
        _clear_content_to_none(version)
        update_version_custody_meta(
            version,
            retrieval_status="failed",
            error=str(e),
            signature_b64=None,
            signing_key_id=None,
            signed_at=None,
        )
        await db.flush()
        raise
    except Exception as e:
        # Leave scratch for resume unless it is a hard policy error with no partial.
        update_version_custody_meta(
            version,
            retrieval_status="failed" if not scratch.exists() else "pending",
            error=str(e),
            bytes_received=scratch.stat().st_size if scratch.exists() else 0,
        )
        # Never leave a half-written final object.
        _remove_backend_object(version, object_key)
        await db.flush()
        if isinstance(e, RetrievalError):
            raise
        raise RetrievalError(str(e)) from e


# Avoid circular import in idempotent path default (legacy HMAC kid retired in R3).
HUB_FALLBACK_KEY = "hub-unknown"


def retrieval_rq_task(payload: dict) -> dict:
    """RQ entrypoint: ``payload`` must include version lookup fields.

    Synchronous wrapper for ``rq worker``. Integration tests call
    :func:`run_retrieval_for_version` directly.
    """
    import asyncio

    return asyncio.run(_retrieval_rq_task_async(payload))


async def _retrieval_rq_task_async(payload: dict) -> dict:
    from app.core.database import AsyncSessionLocal

    version_id = payload["version_id"]
    asset_type = payload["asset_type"]
    model_path = payload.get("version_model")
    async with AsyncSessionLocal() as db:
        # Dynamic model import bytablename would be fragile; caller passes import path.
        if not model_path:
            raise RetrievalError("version_model import path required for RQ task")
        module_name, _, cls_name = model_path.partition(":")
        import importlib

        mod = importlib.import_module(module_name)
        cls = getattr(mod, cls_name)
        version = await db.get(cls, version_id)
        if version is None:
            raise RetrievalError(f"Version {version_id} not found")
        result = await run_retrieval_for_version(
            db,
            version,
            asset_type=asset_type,
            organization_id=payload.get("organization_id"),
            kms_key_reference=payload.get("kms_key_reference"),
            source_uri=payload.get("source_uri"),
        )
        await db.commit()
        return {
            "storage_path": result.storage_path,
            "checksum_sha256": result.checksum_sha256,
            "file_size": result.file_size,
            "skipped_idempotent": result.skipped_idempotent,
            "resumed": result.resumed,
        }


# Silence unused import warning for BinaryIO in type checkers that flag it.
_BinaryIO = BinaryIO
