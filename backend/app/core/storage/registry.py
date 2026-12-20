"""Registry of named :class:`~app.core.storage.base.StorageBackend` factories.

Default backend name
====================

The documented default is ``\"s3\"``, matching ``settings.default_storage_backend``
and the S3-compatible adapter (:class:`~app.core.storage.s3.S3Backend`). The name
refers to the S3 API family (MinIO, Ceph, Cloudflare R2, Wasabi, AWS, …), not the
MinIO client library alone.

Usage
=====

Adapters register at import or startup::

    from app.core.storage.registry import register_storage_backend, get_storage_backend

    register_storage_backend(\"s3\", S3Backend)
    register_storage_backend(\"azure\", lambda: AzureStorageBackend(...))

    backend = get_storage_backend()          # default \"s3\"
    backend = get_storage_backend(\"azure\")  # explicit
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeAlias

from app.core.storage.base import (
    StorageBackend,
    StorageBackendNotRegisteredError,
    StorageConfigurationError,
)

__all__ = [
    "DEFAULT_STORAGE_BACKEND_NAME",
    "register_storage_backend",
    "unregister_storage_backend",
    "registered_storage_backend_names",
    "get_storage_backend",
    "clear_storage_backend_registry",
]

DEFAULT_STORAGE_BACKEND_NAME = "s3"

StorageBackendFactory: TypeAlias = Callable[[], StorageBackend]

_REGISTRY: dict[str, StorageBackendFactory] = {}


def register_storage_backend(name: str, factory: StorageBackendFactory) -> None:
    """Register ``factory`` under ``name`` (case-sensitive).

    ``factory`` is called on each :func:`get_storage_backend` resolution so
    callers receive a fresh instance (or a singleton if the factory caches).

    Raises:
        StorageConfigurationError: if ``name`` is empty or ``factory`` is not callable.
    """
    key = (name or "").strip()
    if not key:
        raise StorageConfigurationError("storage backend name must be a non-empty string")
    if not callable(factory):
        raise StorageConfigurationError(
            f"storage backend factory for {key!r} must be callable, got {type(factory)!r}"
        )
    _REGISTRY[key] = factory


def unregister_storage_backend(name: str) -> None:
    """Remove a registration if present. No-op when ``name`` is unknown."""
    _REGISTRY.pop(name, None)


def clear_storage_backend_registry() -> None:
    """Drop all registrations (test helper)."""
    _REGISTRY.clear()


def registered_storage_backend_names() -> frozenset[str]:
    """Return the set of currently registered backend names."""
    return frozenset(_REGISTRY)


def get_storage_backend(name: str | None = None) -> StorageBackend:
    """Resolve and instantiate a backend by name.

    Args:
        name: Backend name. ``None`` or empty selects
            :data:`DEFAULT_STORAGE_BACKEND_NAME` (``\"s3\"``).

    Raises:
        StorageBackendNotRegisteredError: when no factory is registered for the
            resolved name. The error message names the requested key and lists
            registered names when any exist.
    """
    key = (name or "").strip() or DEFAULT_STORAGE_BACKEND_NAME
    factory = _REGISTRY.get(key)
    if factory is None:
        known = ", ".join(sorted(_REGISTRY)) or "(none)"
        raise StorageBackendNotRegisteredError(
            f"no storage backend registered as {key!r}; known names: {known}"
        )
    backend = factory()
    return backend
