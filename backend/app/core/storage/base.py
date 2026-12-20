"""Storage backend contract (protocol, errors, design decisions).

This module defines the stable surface that MinIO (A1) and Azure (A2) adapters
must satisfy. It deliberately mirrors ``app.core.storage`` (the historical flat
MinIO module at ``storage.py``) rather than inventing a cleaner API.

Design decisions
================

1. Bucket ownership — **constructor / instance state, not a per-call argument**

   Today the bucket is a module-level global (``_BUCKET = settings.minio_bucket``)
   and none of the seven public operations take a bucket parameter. Keeping bucket
   off the method signatures preserves those call shapes exactly.

   Binding the bucket (or container) on the backend instance matches that model
   while allowing later per-asset placement without rewriting the protocol:
   callers can obtain a different ``StorageBackend`` instance (or a selecting
   facade) for a different placement target. A per-call ``bucket=`` argument would
   also unlock placement, but would change every signature relative to today and
   force every call site to learn about buckets. We leave placement mechanisms to
   later work; this contract only refuses to make them impossible.

2. ``ensure_bucket`` — **implementation detail, not part of the protocol**

   The MinIO module exposes ``ensure_bucket()`` and invokes it inside
   ``put_object``, ``put_object_streaming``, and ``get_presigned_upload_url``,
   swallowing ``S3Error`` with a warning. That behaviour is MinIO-specific
   (create-if-missing, best-effort). Azure containers and other backends have
   different provisioning APIs and failure modes.

   Adapters may ensure their target exists privately before writes. Call sites
   that still import ``ensure_bucket`` from the legacy module continue to work
   until A1 ports them; new code should not assume a protocol-level ensure.

3. Error taxonomy — **shared exceptions; backends translate SDK errors**

   Call sites must not branch on MinIO ``S3Error`` vs Azure SDK types. Every
   backend maps vendor errors into the hierarchy below. ``stat_object`` today
   raises ``FileNotFoundError`` for missing keys; :class:`StorageObjectNotFoundError`
   subclasses ``FileNotFoundError`` so existing ``except FileNotFoundError``
   handlers keep working.

Prompt vs ``storage.py`` (corrections)
======================================

When the task prompt was compared to the live module, these differences mattered:

* ``expires_seconds`` is ``int | None = None`` on both presign helpers (settings
  supply the default TTL), not a required ``int``.
* ``content_type`` / ``part_size`` / ``chunk_size`` carry the same defaults as
  today (they are not required arguments without defaults).
* ``remove_object`` currently **swallows** ``S3Error`` (warning only); it does
  not raise ``FileNotFoundError``. The protocol documents that soft-success for
  missing objects is permitted so adapters can match today's behaviour.
* Public ``ensure_bucket`` exists on the flat module but is intentionally absent
  from this seven-operation protocol (see decision 2).
"""

from __future__ import annotations

from typing import BinaryIO, Iterator, Protocol, runtime_checkable

__all__ = [
    "StorageBackend",
    "StorageError",
    "StorageObjectNotFoundError",
    "StorageAuthorizationError",
    "StorageUnavailableError",
    "StorageConfigurationError",
    "StorageBackendNotRegisteredError",
    "StorageInvalidKeyError",
    "StorageInvalidRangeError",
    "StorageInsufficientSpaceError",
]


# ---------------------------------------------------------------------------
# Exception hierarchy
# ---------------------------------------------------------------------------


class StorageError(Exception):
    """Base class for all storage-backend failures.

    Backends must raise subclasses of this type (or
    :class:`StorageObjectNotFoundError`, which also subclasses
    ``FileNotFoundError``) instead of leaking vendor SDK exceptions to callers.
    """


class StorageObjectNotFoundError(StorageError, FileNotFoundError):
    """The named object key does not exist in the backend.

    Raised by :meth:`StorageBackend.stat_object` when the object is missing
    (today's MinIO path raises ``FileNotFoundError``). Also raised by other
    read paths when a backend chooses to surface absence explicitly.

    Multiple inheritance keeps ``except FileNotFoundError`` working for call
    sites written against the flat MinIO module.
    """


class StorageAuthorizationError(StorageError):
    """Credentials were rejected or the caller is forbidden to perform the operation."""


class StorageUnavailableError(StorageError):
    """The backend is unreachable, timed out, or temporarily unable to serve the request."""


class StorageConfigurationError(StorageError):
    """The backend is misconfigured (endpoint, credentials shape, KMS, bucket/container name, …)."""


class StorageInvalidKeyError(StorageError):
    """The object key cannot be stored safely by this backend.

    Raised by backends that map keys onto something with stricter rules than the
    S3 key space (the ``filesystem`` backend refuses empty, absolute, ``.`` /
    ``..`` segments, NUL, backslashes and over-long keys). It is deliberately
    not a ``ValueError``: content routes map ``ValueError`` messages to 404/416,
    and an unsafe key is neither. The API maps it to HTTP 400
    ``storage.invalid_key``.
    """


class StorageInsufficientSpaceError(StorageUnavailableError):
    """The backend's volume has no room for the write (or would drop below its reserve).

    A subclass of :class:`StorageUnavailableError` so existing handlers keep
    working. The API maps it to HTTP 507 ``storage.insufficient_space``.
    """


class StorageInvalidRangeError(StorageUnavailableError):
    """A ranged read starts at or beyond the end of the object.

    The S3 adapter surfaces the same condition (S3 ``InvalidRange``) as a plain
    :class:`StorageUnavailableError`; this subclass keeps that contract while
    naming the cause. Hub callers validate ``Range`` headers before reading, so
    clients see HTTP 416 ``content.range_unsatisfiable`` instead.
    """


class StorageBackendNotRegisteredError(StorageConfigurationError):
    """No factory is registered under the requested backend name.

    Raised by the registry when resolving an unknown name (or when the documented
    default name has no registered implementation yet).
    """


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class StorageBackend(Protocol):
    """Object-storage backend matching the historical MinIO module operations.

    Bucket / container identity is **instance state** (see module docstring).
    Implementations translate vendor errors into the taxonomy above.
    """

    def put_object(
        self,
        object_key: str,
        data: BinaryIO,
        size: int,
        content_type: str = "application/octet-stream",
        *,
        kms_key_reference: str | None = None,
    ) -> None:
        """Upload ``size`` bytes from ``data`` under ``object_key``.

        When the implementation supports SSE-KMS and ``kms_key_reference`` is a
        non-empty string (and the deployment has KMS enabled), the object is
        stored with that key reference. Otherwise the reference is ignored.
        """

    def put_object_streaming(
        self,
        object_key: str,
        data: BinaryIO,
        *,
        content_type: str = "application/octet-stream",
        part_size: int | None = None,
        kms_key_reference: str | None = None,
    ) -> tuple[int, str]:
        """Stream ``data`` with unknown length; return ``(byte_size, sha256_hex)``.

        ``part_size`` ``None`` means the implementation chooses its default part
        size (today: ``settings.content_upload_part_size_bytes``).
        """

    def get_presigned_download_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        """Return a presigned GET URL.

        ``expires_seconds`` ``None`` means the implementation default TTL
        (today: ``settings.content_presign_download_ttl_seconds``).
        """

    def get_presigned_upload_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        """Return a presigned PUT URL for a direct client upload.

        ``expires_seconds`` ``None`` means the implementation default TTL
        (today: ``settings.content_presign_upload_ttl_seconds``).
        """

    def stat_object(self, object_key: str) -> tuple[int, str | None]:
        """Return ``(size, etag)`` for ``object_key``.

        Raises:
            StorageObjectNotFoundError: if the object does not exist.
        """

    def iter_object_chunks(
        self,
        object_key: str,
        *,
        chunk_size: int = 8 * 1024 * 1024,
        offset: int = 0,
        length: int | None = None,
    ) -> Iterator[bytes]:
        """Yield object body chunks (e.g. for checksum recompute or HTTP Range).

        ``offset`` is the first byte to read (0-based). ``length`` ``None`` means
        read through the end of the object; otherwise at most ``length`` bytes.
        """

    def remove_object(self, object_key: str) -> None:
        """Remove ``object_key``.

        Matching today's MinIO helper, absence of the object (and similar soft
        failures) **may** be ignored after logging; the method still returns
        ``None``. Authorization, unavailability, and configuration failures
        must raise the corresponding :class:`StorageError` subclass when the
        delete cannot be attempted meaningfully.
        """
