"""S3-compatible object storage backend (MinIO client library).

This is the historical flat ``storage.py`` implementation moved behind
:class:`~app.core.storage.base.StorageBackend`. The name ``s3`` is the protocol
family (MinIO, Ceph, R2, Wasabi, AWS, …), not the MinIO product.

Brought forward from Wave 1 **A1** by R1.2 (wave0 remediation).
"""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from typing import BinaryIO, Iterator

from minio import Minio
from minio.error import S3Error
from urllib3.exceptions import HTTPError as Urllib3HTTPError

from app.core.config import settings
from app.core.storage.base import (
    StorageAuthorizationError,
    StorageConfigurationError,
    StorageObjectNotFoundError,
    StorageUnavailableError,
)

log = logging.getLogger(__name__)

_NOT_FOUND_CODES = frozenset({"NoSuchKey", "NoSuchObject", "NotFound", "NoSuchBucket"})
_AUTH_CODES = frozenset(
    {
        "AccessDenied",
        "AccessForbidden",
        "InvalidAccessKeyId",
        "SignatureDoesNotMatch",
        "InvalidToken",
        "AccountProblem",
        "AllAccessDisabled",
        "AuthorizationHeaderMalformed",
    }
)


def _translate_s3_error(exc: S3Error, *, object_key: str | None = None) -> Exception:
    """Map a MinIO ``S3Error`` to the shared storage taxonomy."""
    code = getattr(exc, "code", None) or ""
    if code in _NOT_FOUND_CODES:
        return StorageObjectNotFoundError(object_key or code)
    if code in _AUTH_CODES:
        return StorageAuthorizationError(f"S3 authorization failed ({code}): {exc}")
    return StorageUnavailableError(f"S3 request failed ({code or 'unknown'}): {exc}")


def _transport_error(exc: Exception, *, object_key: str | None = None) -> StorageUnavailableError:
    """Map a urllib3 transport failure to :class:`StorageUnavailableError`.

    The MinIO client retries HTTP 500/502/503/504 itself and then raises
    ``urllib3.exceptions.MaxRetryError`` rather than ``S3Error``; connection
    refusals arrive the same way. Without this, those vendor exceptions escaped
    the storage taxonomy (SeaweedFS answers an SSE-KMS PUT with no KMS provider
    with HTTP 500, for example).
    """
    target = f" for {object_key!r}" if object_key else ""
    return StorageUnavailableError(f"S3 transport failure{target}: {exc}")


class _HashingReader:
    """Wrap a binary stream, hashing chunks as they are read for streaming upload."""

    def __init__(self, stream: BinaryIO, *, chunk_size: int):
        self._stream = stream
        self._chunk_size = chunk_size
        self._hasher = hashlib.sha256()
        self.bytes_read = 0

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self._chunk_size
        chunk = self._stream.read(size)
        if chunk:
            self._hasher.update(chunk)
            self.bytes_read += len(chunk)
        return chunk

    def digest_hex(self) -> str:
        return self._hasher.hexdigest()


class S3Backend:
    """S3 API backend using the MinIO Python client against settings credentials."""

    def __init__(
        self,
        *,
        bucket: str | None = None,
        region: str | None = None,
        client: Minio | None = None,
    ) -> None:
        self._bucket = bucket if bucket is not None else settings.minio_bucket
        self._region = region
        self._client_override = client

    @property
    def bucket(self) -> str:
        return self._bucket

    @property
    def region(self) -> str | None:
        return self._region

    def _client(self) -> Minio:
        if self._client_override is not None:
            return self._client_override
        try:
            return Minio(
                settings.minio_endpoint,
                access_key=settings.minio_access_key,
                secret_key=settings.minio_secret_key,
                secure=settings.minio_secure,
                region=self._region,
            )
        except Exception as exc:
            raise StorageConfigurationError(
                f"failed to construct S3 client for endpoint {settings.minio_endpoint!r}: {exc}"
            ) from exc

    def ensure_bucket(self) -> None:
        """Create the bucket if missing.

        Matches the historical helper: ``S3Error`` is logged and not re-raised so
        API startup and first-upload paths stay resilient when the probe races.
        """
        try:
            client = self._client()
            if not client.bucket_exists(self._bucket):
                client.make_bucket(self._bucket)
                log.info("Created S3 bucket %s", self._bucket)
        except S3Error as e:
            log.warning("S3 ensure_bucket: %s", e)
        except StorageConfigurationError:
            raise

    def _sse(self, kms_key_reference: str | None):
        ref = (kms_key_reference or "").strip()
        if not ref or not settings.minio_sse_kms_enabled:
            return None
        try:
            from minio.sse import SseKMS

            # MinIO's SseKMS requires an encryption-context dict (AWS KMS).
            # Empty context is valid when the operator has not configured one.
            return SseKMS(ref, {})
        except Exception as e:
            log.error("SSE-KMS requested but could not build SseKMS (%s): %s", ref[:32], e)
            raise StorageConfigurationError(
                f"SSE-KMS requested but SseKMS could not be built for key {ref[:32]!r}: {e}"
            ) from e

    def put_object(
        self,
        object_key: str,
        data: BinaryIO,
        size: int,
        content_type: str = "application/octet-stream",
        *,
        kms_key_reference: str | None = None,
    ) -> None:
        client = self._client()
        self.ensure_bucket()
        sse = self._sse(kms_key_reference)
        try:
            client.put_object(
                self._bucket,
                object_key,
                data,
                size,
                content_type=content_type,
                sse=sse,
            )
        except S3Error as e:
            raise _translate_s3_error(e, object_key=object_key) from e
        except Urllib3HTTPError as e:
            raise _transport_error(e, object_key=object_key) from e

    def put_object_streaming(
        self,
        object_key: str,
        data: BinaryIO,
        *,
        content_type: str = "application/octet-stream",
        part_size: int | None = None,
        kms_key_reference: str | None = None,
    ) -> tuple[int, str]:
        client = self._client()
        self.ensure_bucket()
        part = part_size or settings.content_upload_part_size_bytes
        reader = _HashingReader(data, chunk_size=part)
        sse = self._sse(kms_key_reference)
        try:
            # MinIO accepts -1 length with part_size for unknown-length streams.
            client.put_object(
                self._bucket,
                object_key,
                reader,
                length=-1,
                part_size=part,
                content_type=content_type,
                sse=sse,
            )
        except S3Error as e:
            raise _translate_s3_error(e, object_key=object_key) from e
        except Urllib3HTTPError as e:
            raise _transport_error(e, object_key=object_key) from e
        return reader.bytes_read, reader.digest_hex()

    def get_presigned_download_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        ttl = (
            expires_seconds
            if expires_seconds is not None
            else settings.content_presign_download_ttl_seconds
        )
        client = self._client()
        try:
            return client.presigned_get_object(
                self._bucket, object_key, expires=timedelta(seconds=ttl)
            )
        except S3Error as e:
            raise _translate_s3_error(e, object_key=object_key) from e
        except Urllib3HTTPError as e:
            raise _transport_error(e, object_key=object_key) from e

    def get_presigned_upload_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        ttl = (
            expires_seconds
            if expires_seconds is not None
            else settings.content_presign_upload_ttl_seconds
        )
        client = self._client()
        self.ensure_bucket()
        try:
            return client.presigned_put_object(
                self._bucket, object_key, expires=timedelta(seconds=ttl)
            )
        except S3Error as e:
            raise _translate_s3_error(e, object_key=object_key) from e
        except Urllib3HTTPError as e:
            raise _transport_error(e, object_key=object_key) from e

    def stat_object(self, object_key: str) -> tuple[int, str | None]:
        client = self._client()
        try:
            st = client.stat_object(self._bucket, object_key)
        except S3Error as e:
            mapped = _translate_s3_error(e, object_key=object_key)
            if isinstance(mapped, StorageObjectNotFoundError):
                raise mapped from e
            raise mapped from e
        except Urllib3HTTPError as e:
            raise _transport_error(e, object_key=object_key) from e
        return int(st.size or 0), getattr(st, "etag", None)

    def iter_object_chunks(
        self,
        object_key: str,
        *,
        chunk_size: int = 8 * 1024 * 1024,
        offset: int = 0,
        length: int | None = None,
    ) -> Iterator[bytes]:
        if chunk_size <= 0:
            raise StorageConfigurationError("chunk_size must be positive")
        if offset < 0:
            raise StorageConfigurationError("offset must be non-negative")
        if length is not None and length < 0:
            raise StorageConfigurationError("length must be non-negative")
        client = self._client()
        get_kwargs: dict = {}
        if offset:
            get_kwargs["offset"] = offset
        if length is not None:
            get_kwargs["length"] = length
        try:
            response = client.get_object(self._bucket, object_key, **get_kwargs)
        except S3Error as e:
            raise _translate_s3_error(e, object_key=object_key) from e
        except Urllib3HTTPError as e:
            raise _transport_error(e, object_key=object_key) from e
        remaining = length
        try:
            while True:
                read_size = chunk_size
                if remaining is not None:
                    if remaining <= 0:
                        break
                    read_size = min(chunk_size, remaining)
                chunk = response.read(read_size)
                if not chunk:
                    break
                if remaining is not None:
                    remaining -= len(chunk)
                yield chunk
        finally:
            response.close()
            response.release_conn()

    def remove_object(self, object_key: str) -> None:
        try:
            client = self._client()
            client.remove_object(self._bucket, object_key)
        except S3Error as e:
            code = getattr(e, "code", None) or ""
            if code in _NOT_FOUND_CODES:
                # Historical behaviour: missing objects are a soft success.
                log.warning("S3 remove_object %s: %s", object_key, e)
                return
            if code in _AUTH_CODES:
                raise StorageAuthorizationError(
                    f"S3 authorization failed on remove ({code}): {e}"
                ) from e
            # Other soft failures matched the old warning-only path.
            log.warning("S3 remove_object %s: %s", object_key, e)
        except Urllib3HTTPError as e:
            raise _transport_error(e, object_key=object_key) from e
