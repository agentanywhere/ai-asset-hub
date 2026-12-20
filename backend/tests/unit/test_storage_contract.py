"""Unit tests for the storage backend contract and reusable conformance suite.

A1 / A2: point your backend at :class:`StorageBackendConformanceSuite` by
subclassing it in your own test module and overriding the ``backend`` fixture::

    from tests.unit.test_storage_contract import StorageBackendConformanceSuite

    class TestMinioConformance(StorageBackendConformanceSuite):
        @pytest.fixture
        def backend(self):
            return MinioStorageBackend(...)

This module also ships an in-memory fake used only here to prove the suite is
executable before real adapters exist.
"""

from __future__ import annotations

import hashlib
import inspect
import io
from collections.abc import Iterator
from typing import BinaryIO, get_type_hints

import pytest

from app.core.storage.base import (
    StorageAuthorizationError,
    StorageBackend,
    StorageBackendNotRegisteredError,
    StorageConfigurationError,
    StorageError,
    StorageObjectNotFoundError,
    StorageUnavailableError,
)
from app.core.storage.registry import (
    DEFAULT_STORAGE_BACKEND_NAME,
    clear_storage_backend_registry,
    get_storage_backend,
    register_storage_backend,
    registered_storage_backend_names,
    unregister_storage_backend,
)


# ---------------------------------------------------------------------------
# In-memory fake (test-only) — satisfies StorageBackend for conformance proof
# ---------------------------------------------------------------------------


class _InMemoryStorageBackend:
    """Minimal backend for conformance tests; not a production adapter."""

    def __init__(self) -> None:
        self._objects: dict[str, tuple[bytes, str | None]] = {}

    def put_object(
        self,
        object_key: str,
        data: BinaryIO,
        size: int,
        content_type: str = "application/octet-stream",
        *,
        kms_key_reference: str | None = None,
    ) -> None:
        del content_type, kms_key_reference
        payload = data.read(size)
        if len(payload) != size:
            raise StorageUnavailableError(
                f"short read for {object_key!r}: expected {size}, got {len(payload)}"
            )
        self._objects[object_key] = (payload, '"inmemory"')

    def put_object_streaming(
        self,
        object_key: str,
        data: BinaryIO,
        *,
        content_type: str = "application/octet-stream",
        part_size: int | None = None,
        kms_key_reference: str | None = None,
    ) -> tuple[int, str]:
        del content_type, part_size, kms_key_reference
        hasher = hashlib.sha256()
        chunks: list[bytes] = []
        while True:
            piece = data.read(64 * 1024)
            if not piece:
                break
            hasher.update(piece)
            chunks.append(piece)
        payload = b"".join(chunks)
        self._objects[object_key] = (payload, '"inmemory"')
        return len(payload), hasher.hexdigest()

    def get_presigned_download_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        del expires_seconds
        if object_key not in self._objects:
            raise StorageObjectNotFoundError(object_key)
        return f"memory://download/{object_key}"

    def get_presigned_upload_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        del expires_seconds
        return f"memory://upload/{object_key}"

    def stat_object(self, object_key: str) -> tuple[int, str | None]:
        try:
            payload, etag = self._objects[object_key]
        except KeyError as exc:
            raise StorageObjectNotFoundError(object_key) from exc
        return len(payload), etag

    def iter_object_chunks(
        self,
        object_key: str,
        *,
        chunk_size: int = 8 * 1024 * 1024,
    ) -> Iterator[bytes]:
        try:
            payload, _ = self._objects[object_key]
        except KeyError as exc:
            raise StorageObjectNotFoundError(object_key) from exc
        if chunk_size <= 0:
            raise StorageConfigurationError("chunk_size must be positive")
        for i in range(0, len(payload), chunk_size):
            yield payload[i : i + chunk_size]

    def remove_object(self, object_key: str) -> None:
        self._objects.pop(object_key, None)


# ---------------------------------------------------------------------------
# Protocol / exception / registry unit tests
# ---------------------------------------------------------------------------


class TestStorageExceptionHierarchy:
    def test_object_not_found_is_storage_error_and_file_not_found(self) -> None:
        err = StorageObjectNotFoundError("missing-key")
        assert isinstance(err, StorageError)
        assert isinstance(err, FileNotFoundError)
        assert isinstance(err, OSError)

    def test_authorization_unavailable_configuration_are_storage_errors(self) -> None:
        for exc_type in (
            StorageAuthorizationError,
            StorageUnavailableError,
            StorageConfigurationError,
            StorageBackendNotRegisteredError,
        ):
            err = exc_type("x")
            assert isinstance(err, StorageError)
            assert not isinstance(err, FileNotFoundError)

    def test_backend_not_registered_is_configuration_error(self) -> None:
        assert issubclass(StorageBackendNotRegisteredError, StorageConfigurationError)


class TestStorageBackendProtocolStructural:
    def test_inmemory_backend_satisfies_runtime_checkable_protocol(self) -> None:
        backend = _InMemoryStorageBackend()
        assert isinstance(backend, StorageBackend)

    def test_protocol_declares_seven_operations(self) -> None:
        required = {
            "put_object",
            "put_object_streaming",
            "get_presigned_download_url",
            "get_presigned_upload_url",
            "stat_object",
            "iter_object_chunks",
            "remove_object",
        }
        assert required <= set(StorageBackend.__protocol_attrs__)  # type: ignore[attr-defined]

    def test_put_object_signature_matches_legacy_shape(self) -> None:
        sig = inspect.signature(StorageBackend.put_object)
        params = list(sig.parameters)
        assert params == [
            "self",
            "object_key",
            "data",
            "size",
            "content_type",
            "kms_key_reference",
        ]
        assert sig.parameters["content_type"].default == "application/octet-stream"
        assert sig.parameters["kms_key_reference"].kind is inspect.Parameter.KEYWORD_ONLY
        assert sig.parameters["kms_key_reference"].default is None

    def test_presign_expires_seconds_optional(self) -> None:
        for name in ("get_presigned_download_url", "get_presigned_upload_url"):
            sig = inspect.signature(getattr(StorageBackend, name))
            expires = sig.parameters["expires_seconds"]
            assert expires.default is None

    def test_iter_object_chunks_default_chunk_size(self) -> None:
        sig = inspect.signature(StorageBackend.iter_object_chunks)
        assert sig.parameters["chunk_size"].default == 8 * 1024 * 1024
        assert sig.parameters["chunk_size"].kind is inspect.Parameter.KEYWORD_ONLY

    def test_stat_object_return_annotation(self) -> None:
        hints = get_type_hints(StorageBackend.stat_object)
        assert hints["return"] == tuple[int, str | None]


class TestStorageRegistry:
    @pytest.fixture(autouse=True)
    def _clean_registry(self) -> Iterator[None]:
        clear_storage_backend_registry()
        yield
        clear_storage_backend_registry()
        # Package import registers default adapters; restore after isolation.
        from app.core.storage import register_builtin_storage_backends

        register_builtin_storage_backends()

    def test_default_name_is_s3(self) -> None:
        assert DEFAULT_STORAGE_BACKEND_NAME == "s3"

    def test_unknown_name_raises_specific_error(self) -> None:
        with pytest.raises(StorageBackendNotRegisteredError, match="no-such-backend") as ei:
            get_storage_backend("no-such-backend")
        assert isinstance(ei.value, StorageConfigurationError)

    def test_default_unregistered_raises_for_s3(self) -> None:
        with pytest.raises(StorageBackendNotRegisteredError, match="s3"):
            get_storage_backend()

    def test_register_and_resolve(self) -> None:
        register_storage_backend("s3", _InMemoryStorageBackend)
        backend = get_storage_backend()
        assert isinstance(backend, StorageBackend)
        assert "s3" in registered_storage_backend_names()

    def test_explicit_name_resolve(self) -> None:
        register_storage_backend("azure", _InMemoryStorageBackend)
        backend = get_storage_backend("azure")
        assert isinstance(backend, _InMemoryStorageBackend)

    def test_unregister_then_unknown(self) -> None:
        register_storage_backend("tmp", _InMemoryStorageBackend)
        unregister_storage_backend("tmp")
        with pytest.raises(StorageBackendNotRegisteredError):
            get_storage_backend("tmp")

    def test_empty_name_on_register_raises_configuration_error(self) -> None:
        with pytest.raises(StorageConfigurationError, match="non-empty"):
            register_storage_backend("  ", _InMemoryStorageBackend)

    def test_settings_default_backend_is_registered_name(self) -> None:
        """Guard: settings and registry must agree on the default backend name.

        Wave 0 latent bug was registry ``\"minio\"`` vs settings ``\"s3\"``.
        """
        from app.core.config import settings
        from app.core.storage import _register_default_s3_backend

        _register_default_s3_backend()
        assert settings.default_storage_backend == DEFAULT_STORAGE_BACKEND_NAME
        assert settings.default_storage_backend == "s3"
        assert settings.default_storage_backend in registered_storage_backend_names()


class TestModuleLevelDelegates:
    def test_remove_object_attribute_is_patchable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """governance_retention patches ``app.core.storage.remove_object`` by dotted path."""
        import app.core.storage as storage_mod

        seen: list[str] = []

        def _fake(key: str) -> None:
            seen.append(key)

        monkeypatch.setattr("app.core.storage.remove_object", _fake)
        storage_mod.remove_object("modules/x/pkg.tgz")
        assert seen == ["modules/x/pkg.tgz"]

    def test_s3_backend_satisfies_protocol(self) -> None:
        from app.core.storage.s3 import S3Backend

        assert isinstance(S3Backend(), StorageBackend)


# ---------------------------------------------------------------------------
# Reusable conformance suite (A1 / A2 subclass this)
# ---------------------------------------------------------------------------


class StorageBackendConformanceSuite:
    """Behavioral checks every :class:`StorageBackend` must pass.

    Subclass in adapter test modules and override :meth:`backend`.
    """

    @pytest.fixture
    def backend(self) -> StorageBackend:
        raise NotImplementedError(
            "Adapter tests must override the backend fixture to return a StorageBackend"
        )

    def test_runtime_checkable(self, backend: StorageBackend) -> None:
        assert isinstance(backend, StorageBackend)

    def test_stat_missing_raises_object_not_found(self, backend: StorageBackend) -> None:
        with pytest.raises(StorageObjectNotFoundError) as ei:
            backend.stat_object("__conformance__/does-not-exist")
        assert isinstance(ei.value, FileNotFoundError)

    def test_put_stat_iter_remove_roundtrip(self, backend: StorageBackend) -> None:
        key = "__conformance__/roundtrip.bin"
        payload = b"storage-contract-roundtrip"
        backend.put_object(key, io.BytesIO(payload), len(payload), "application/octet-stream")
        size, etag = backend.stat_object(key)
        assert size == len(payload)
        assert etag is None or isinstance(etag, str)
        rebuilt = b"".join(backend.iter_object_chunks(key, chunk_size=4))
        assert rebuilt == payload
        backend.remove_object(key)
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object(key)

    def test_put_object_streaming_returns_size_and_sha256(self, backend: StorageBackend) -> None:
        key = "__conformance__/stream.bin"
        payload = b"abc123-streaming"
        size, digest = backend.put_object_streaming(
            key,
            io.BytesIO(payload),
            content_type="application/octet-stream",
        )
        assert size == len(payload)
        assert digest == hashlib.sha256(payload).hexdigest()
        assert backend.stat_object(key)[0] == size
        backend.remove_object(key)

    def test_presigned_urls_are_non_empty_strings(self, backend: StorageBackend) -> None:
        key = "__conformance__/presign.bin"
        backend.put_object(key, io.BytesIO(b"x"), 1)
        download = backend.get_presigned_download_url(key, expires_seconds=60)
        upload = backend.get_presigned_upload_url(key, expires_seconds=60)
        assert isinstance(download, str) and download
        assert isinstance(upload, str) and upload
        backend.remove_object(key)

    def test_remove_missing_is_soft_success(self, backend: StorageBackend) -> None:
        # Matches today's MinIO remove_object: missing key does not raise.
        assert backend.remove_object("__conformance__/never-created") is None


class TestInMemoryConformance(StorageBackendConformanceSuite):
    """Runs the reusable suite against the in-memory fake."""

    @pytest.fixture
    def backend(self) -> StorageBackend:
        return _InMemoryStorageBackend()
