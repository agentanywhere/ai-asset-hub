"""Per-version object-storage placement resolution."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from app.core.config import get_settings
from app.core.edition import require_multi_backend_orchestration
from app.core.storage.azure_blob import AzureBlobBackend
from app.core.storage.base import StorageBackend, StorageConfigurationError
from app.core.storage.registry import get_storage_backend
from app.core.storage.s3 import S3Backend

PLACEMENT_FIELDS = frozenset({"storage_backend", "storage_bucket", "storage_region"})


@dataclass(frozen=True)
class ResolvedStoragePlacement:
    backend_name: str
    bucket: str | None
    region: str | None
    backend: StorageBackend


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _default_bucket(backend_name: str) -> str | None:
    settings = get_settings()
    if backend_name == "s3":
        return _clean(settings.minio_bucket)
    if backend_name == "azure":
        return _clean(settings.azure_blob_container)
    return None


def placement_values(source: Any) -> dict[str, str | None]:
    """Return normalised placement values from an ORM object or mapping."""
    if isinstance(source, Mapping):
        getter = source.get
    else:
        def getter(key: str) -> Any:
            return getattr(source, key, None)

    return {field: _clean(getter(field)) for field in PLACEMENT_FIELDS}


def placement_requires_orchestration(source: Any) -> bool:
    """Whether explicit placement differs from the deployment-wide default."""
    values = placement_values(source)
    settings = get_settings()
    default_name = _clean(settings.default_storage_backend) or "s3"
    requested_name = values["storage_backend"] or default_name
    requested_bucket = values["storage_bucket"]
    requested_region = values["storage_region"]
    return (
        requested_name != default_name
        or (
            requested_bucket is not None
            and requested_bucket != _default_bucket(requested_name)
        )
        or requested_region is not None
    )


def require_placement_allowed(source: Any) -> None:
    if placement_requires_orchestration(source):
        require_multi_backend_orchestration()


def apply_storage_placement(version: Any, source: Any) -> None:
    """Validate the edition boundary and write placement fields to a version."""
    values = placement_values(source)
    require_placement_allowed(values)
    for field, value in values.items():
        setattr(version, field, value)


def resolve_storage_placement(version: Any) -> ResolvedStoragePlacement:
    """Resolve effective backend, bucket and region for a version.

    Null version columns preserve compatibility by selecting the deployment
    default backend and that adapter's configured bucket or container.
    """
    values = placement_values(version)
    settings = get_settings()
    name = values["storage_backend"] or _clean(settings.default_storage_backend) or "s3"
    bucket = values["storage_bucket"]
    region = values["storage_region"]
    backend = get_storage_backend(name)

    if isinstance(backend, S3Backend) and (bucket is not None or region is not None):
        backend = S3Backend(bucket=bucket or backend.bucket, region=region)
    elif isinstance(backend, AzureBlobBackend) and (bucket is not None or region is not None):
        backend = AzureBlobBackend(container=bucket or backend.container, region=region)
    elif (bucket is not None or region is not None) and name not in {"s3", "azure"}:
        raise StorageConfigurationError(
            f"storage backend {name!r} does not support bucket or region placement"
        )

    effective_bucket = bucket
    if effective_bucket is None:
        effective_bucket = getattr(
            backend,
            "bucket",
            getattr(backend, "container", None),
        )
    effective_region = region or getattr(backend, "region", None)
    return ResolvedStoragePlacement(
        backend_name=name,
        bucket=_clean(effective_bucket),
        region=_clean(effective_region),
        backend=backend,
    )


def resolve_storage_backend(version: Any) -> StorageBackend:
    return resolve_storage_placement(version).backend
