"""Object storage package: contract, S3/Azure backends, and module-level delegates.

Call sites keep ``from app.core.storage import put_object`` (and siblings). Those
names delegate to the backend selected by ``settings.default_storage_backend``.

Contract surface::

    from app.core.storage.base import StorageBackend, StorageObjectNotFoundError, ...
    from app.core.storage.registry import get_storage_backend, register_storage_backend
    from app.core.storage.s3 import S3Backend
    from app.core.storage.azure_blob import AzureBlobBackend
    from app.core.storage.filesystem import FilesystemBackend

``filesystem`` (local directory, opt-in) is registered beside ``s3`` and ``azure``;
see docs/explanation/filesystem-backend.md.
"""

from __future__ import annotations

from typing import BinaryIO, Iterator

from app.core.config import get_settings
from app.core.storage.azure_blob import AzureBlobBackend
from app.core.storage.base import (
    StorageAuthorizationError,
    StorageBackend,
    StorageBackendNotRegisteredError,
    StorageConfigurationError,
    StorageError,
    StorageInsufficientSpaceError,
    StorageInvalidKeyError,
    StorageInvalidRangeError,
    StorageObjectNotFoundError,
    StorageUnavailableError,
)
from app.core.storage.filesystem import FilesystemBackend
from app.core.storage.registry import (
    DEFAULT_STORAGE_BACKEND_NAME,
    clear_storage_backend_registry,
    get_storage_backend,
    register_storage_backend,
    registered_storage_backend_names,
    unregister_storage_backend,
)
from app.core.storage.s3 import S3Backend


def _default_backend() -> StorageBackend:
    """Resolve the configured deployment default through the registry."""
    return get_storage_backend(get_settings().default_storage_backend)


def ensure_bucket() -> None:
    """Create the default bucket if it does not exist."""
    _default_backend().ensure_bucket()


def put_object(
    object_key: str,
    data: BinaryIO,
    size: int,
    content_type: str = "application/octet-stream",
    *,
    kms_key_reference: str | None = None,
) -> None:
    _default_backend().put_object(
        object_key,
        data,
        size,
        content_type,
        kms_key_reference=kms_key_reference,
    )


def put_object_streaming(
    object_key: str,
    data: BinaryIO,
    *,
    content_type: str = "application/octet-stream",
    part_size: int | None = None,
    kms_key_reference: str | None = None,
) -> tuple[int, str]:
    return _default_backend().put_object_streaming(
        object_key,
        data,
        content_type=content_type,
        part_size=part_size,
        kms_key_reference=kms_key_reference,
    )


def get_presigned_download_url(
    object_key: str, expires_seconds: int | None = None
) -> str:
    return _default_backend().get_presigned_download_url(object_key, expires_seconds)


def get_presigned_upload_url(
    object_key: str, expires_seconds: int | None = None
) -> str:
    return _default_backend().get_presigned_upload_url(object_key, expires_seconds)


def stat_object(object_key: str) -> tuple[int, str | None]:
    return _default_backend().stat_object(object_key)


def iter_object_chunks(
    object_key: str,
    *,
    chunk_size: int = 8 * 1024 * 1024,
    offset: int = 0,
    length: int | None = None,
) -> Iterator[bytes]:
    return _default_backend().iter_object_chunks(
        object_key, chunk_size=chunk_size, offset=offset, length=length
    )


def remove_object(object_key: str) -> None:
    _default_backend().remove_object(object_key)


def _register_default_s3_backend() -> None:
    """Idempotent registration of the S3 adapter under the documented default name."""
    if DEFAULT_STORAGE_BACKEND_NAME not in registered_storage_backend_names():
        register_storage_backend(DEFAULT_STORAGE_BACKEND_NAME, S3Backend)


def _register_azure_backend() -> None:
    """Idempotent registration of the Azure Blob adapter as ``azure``."""
    if "azure" not in registered_storage_backend_names():
        register_storage_backend("azure", AzureBlobBackend)


def _register_filesystem_backend() -> None:
    """Idempotent registration of the local-filesystem adapter as ``filesystem``."""
    if "filesystem" not in registered_storage_backend_names():
        register_storage_backend("filesystem", FilesystemBackend)


def register_builtin_storage_backends() -> None:
    """Register every adapter shipped in this package (idempotent)."""
    _register_default_s3_backend()
    _register_azure_backend()
    _register_filesystem_backend()


register_builtin_storage_backends()

__all__ = [
    # Contract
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
    "DEFAULT_STORAGE_BACKEND_NAME",
    "register_storage_backend",
    "unregister_storage_backend",
    "registered_storage_backend_names",
    "get_storage_backend",
    "clear_storage_backend_registry",
    "S3Backend",
    "AzureBlobBackend",
    "FilesystemBackend",
    "register_builtin_storage_backends",
    # Module-level delegates (call-site compatible)
    "ensure_bucket",
    "put_object",
    "put_object_streaming",
    "get_presigned_download_url",
    "get_presigned_upload_url",
    "stat_object",
    "iter_object_chunks",
    "remove_object",
]
