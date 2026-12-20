"""Unit tests for AzureBlobBackend: conformance (mocked), errors, BYOK/CPK."""

from __future__ import annotations

import base64
import hashlib
import io
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import (
    ClientAuthenticationError,
    HttpResponseError,
    ResourceNotFoundError,
    ServiceRequestError,
)

from app.core.storage.azure_blob import AzureBlobBackend, _translate_azure_error
from app.core.storage.base import (
    StorageAuthorizationError,
    StorageBackend,
    StorageConfigurationError,
    StorageObjectNotFoundError,
    StorageUnavailableError,
)
from app.core.storage.registry import (
    get_storage_backend,
    registered_storage_backend_names,
)
from tests.unit.test_storage_contract import StorageBackendConformanceSuite


# ---------------------------------------------------------------------------
# Error translation (each mapping must be raised, not assumed)
# ---------------------------------------------------------------------------


class TestAzureErrorTranslation:
    def test_resource_not_found(self) -> None:
        mapped = _translate_azure_error(ResourceNotFoundError("gone"), object_key="k")
        assert isinstance(mapped, StorageObjectNotFoundError)
        assert isinstance(mapped, FileNotFoundError)

    def test_client_authentication(self) -> None:
        mapped = _translate_azure_error(ClientAuthenticationError("bad key"))
        assert isinstance(mapped, StorageAuthorizationError)

    def test_http_403(self) -> None:
        exc = HttpResponseError("forbidden")
        exc.status_code = 403
        exc.error_code = "AuthorizationFailure"
        mapped = _translate_azure_error(exc, object_key="k")
        assert isinstance(mapped, StorageAuthorizationError)

    def test_http_404(self) -> None:
        exc = HttpResponseError("missing")
        exc.status_code = 404
        exc.error_code = "BlobNotFound"
        mapped = _translate_azure_error(exc, object_key="missing-key")
        assert isinstance(mapped, StorageObjectNotFoundError)

    def test_service_request(self) -> None:
        mapped = _translate_azure_error(ServiceRequestError("timeout"))
        assert isinstance(mapped, StorageUnavailableError)

    def test_http_503(self) -> None:
        exc = HttpResponseError("unavailable")
        exc.status_code = 503
        exc.error_code = "ServerBusy"
        mapped = _translate_azure_error(exc)
        assert isinstance(mapped, StorageUnavailableError)

    def test_stat_object_raises_translated_not_found(self) -> None:
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            account_key="k",
            service_client=MagicMock(),
        )
        blob = MagicMock()
        blob.get_blob_properties.side_effect = ResourceNotFoundError("nope")
        backend._service_client_override.get_blob_client.return_value = blob
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("missing")

    def test_put_object_raises_translated_auth(self) -> None:
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            account_key="k",
            service_client=MagicMock(),
        )
        backend.ensure_container = MagicMock()  # type: ignore[method-assign]
        blob = MagicMock()
        blob.upload_blob.side_effect = ClientAuthenticationError("denied")
        backend._service_client_override.get_blob_client.return_value = blob
        with pytest.raises(StorageAuthorizationError):
            backend.put_object("k", io.BytesIO(b"x"), 1)

    def test_put_raises_translated_unavailable(self) -> None:
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            account_key="k",
            service_client=MagicMock(),
        )
        backend.ensure_container = MagicMock()  # type: ignore[method-assign]
        blob = MagicMock()
        blob.upload_blob.side_effect = ServiceRequestError("down")
        backend._service_client_override.get_blob_client.return_value = blob
        with pytest.raises(StorageUnavailableError):
            backend.put_object("k", io.BytesIO(b"x"), 1)

    def test_missing_config_raises_configuration_error(self) -> None:
        backend = AzureBlobBackend(container="", account_name="", credential_reference=None)
        with pytest.raises(StorageConfigurationError, match="azure_blob_account_name"):
            backend._require_configured()

    def test_key_vault_credential_reference_rejected(self) -> None:
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            credential_reference="https://myvault.vault.azure.net/secrets/x",
        )
        with pytest.raises(StorageConfigurationError, match="environment variable name"):
            backend._resolve_secret_material()

    def test_unset_credential_env_raises_configuration(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("AIHUB_AZURE_KEY_FOR_TEST", raising=False)
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            credential_reference="AIHUB_AZURE_KEY_FOR_TEST",
        )
        with pytest.raises(StorageConfigurationError, match="unset or empty"):
            backend._resolve_secret_material()


# ---------------------------------------------------------------------------
# BYOK / CPK
# ---------------------------------------------------------------------------


class TestAzureCustomerProvidedKey:
    def test_disabled_flag_ignores_reference(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
            False,
        )
        backend = AzureBlobBackend(container="c", account_name="a", account_key="k")
        assert backend._customer_provided_key("arn:aws:kms:us-east-1:123:key/x") is None

    def test_s3_arn_rejected_when_enabled(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
            True,
        )
        backend = AzureBlobBackend(container="c", account_name="a", account_key="k")
        with pytest.raises(StorageConfigurationError, match="cannot drive Azure"):
            backend._customer_provided_key("arn:aws:kms:region:123:key/abcd")

    def test_key_vault_uri_rejected_when_enabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
            True,
        )
        backend = AzureBlobBackend(container="c", account_name="a", account_key="k")
        with pytest.raises(StorageConfigurationError, match="Key Vault"):
            backend._customer_provided_key(
                "https://contoso.vault.azure.net/keys/cmk/version"
            )

    def test_base64_aes256_builds_cpk(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
            True,
        )
        raw = b"\x01" * 32
        ref = base64.b64encode(raw).decode("ascii")
        backend = AzureBlobBackend(container="c", account_name="a", account_key="k")
        cpk = backend._customer_provided_key(ref)
        assert cpk is not None
        assert cpk.key_value == ref
        assert cpk.key_hash == base64.b64encode(hashlib.sha256(raw).digest()).decode(
            "ascii"
        )

    def test_wrong_length_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
            True,
        )
        ref = base64.b64encode(b"short").decode("ascii")
        backend = AzureBlobBackend(container="c", account_name="a", account_key="k")
        with pytest.raises(StorageConfigurationError, match="32 bytes"):
            backend._customer_provided_key(ref)


# ---------------------------------------------------------------------------
# Registry + protocol
# ---------------------------------------------------------------------------


class TestAzureRegistration:
    def test_azure_is_registered_on_package_import(self) -> None:
        import app.core.storage as storage_mod

        storage_mod._register_azure_backend()
        assert "azure" in registered_storage_backend_names()
        backend = get_storage_backend("azure")
        assert isinstance(backend, AzureBlobBackend)

    def test_satisfies_protocol(self) -> None:
        assert isinstance(
            AzureBlobBackend(container="c", account_name="a", account_key="k"),
            StorageBackend,
        )


# ---------------------------------------------------------------------------
# Fake service client conformance (no network)
# ---------------------------------------------------------------------------


class _FakeBlobClient:
    def __init__(self, store: dict[str, bytes], key: str) -> None:
        self._store = store
        self._key = key
        self.url = f"https://example.blob.core.windows.net/c/{key}"
        self._blocks: dict[str, bytes] = {}

    def upload_blob(self, data, length=None, overwrite=False, content_settings=None, cpk=None):
        del overwrite, content_settings, cpk
        if hasattr(data, "read"):
            payload = data.read(length if length is not None else -1)
        else:
            payload = data
        self._store[self._key] = payload

    def stage_block(self, block_id, data, length=None, cpk=None):
        del cpk
        chunk = data if isinstance(data, (bytes, bytearray)) else data.read(length or -1)
        self._blocks[block_id] = bytes(chunk)

    def commit_block_list(self, block_list, content_settings=None, cpk=None):
        del content_settings, cpk
        parts = [self._blocks[block.id] for block in block_list]
        self._store[self._key] = b"".join(parts)
        self._blocks = {}

    def download_blob(self, offset=None, length=None, max_chunk_size=None):
        if self._key not in self._store:
            raise ResourceNotFoundError("BlobNotFound")
        payload = self._store[self._key]
        start = offset or 0
        end = len(payload) if length is None else start + length
        slice_ = payload[start:end]

        class _DL:
            def readall(self_inner):
                return slice_

            def chunks(self_inner):
                step = max_chunk_size or len(slice_) or 1
                for i in range(0, len(slice_), step):
                    yield slice_[i : i + step]

        return _DL()

    def get_blob_properties(self):
        if self._key not in self._store:
            raise ResourceNotFoundError("BlobNotFound")
        payload = self._store[self._key]
        return SimpleNamespace(size=len(payload), etag='"fake"')
    def delete_blob(self):
        if self._key not in self._store:
            raise ResourceNotFoundError("BlobNotFound")
        del self._store[self._key]


class _FakeServiceClient:
    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}
        self.containers: set[str] = set()

    def create_container(self, name: str) -> None:
        self.containers.add(name)

    def get_blob_client(self, container: str, blob: str) -> _FakeBlobClient:
        del container
        return _FakeBlobClient(self.store, blob)


class TestAzureConformance(StorageBackendConformanceSuite):
    """Conformance against AzureBlobBackend with a fake service client (no network)."""

    @pytest.fixture
    def backend(self) -> StorageBackend:
        svc = _FakeServiceClient()
        be = AzureBlobBackend(
            container="conformance",
            account_name="devstoreaccount1",
            account_key="not-used-with-override",
            service_client=svc,
        )

        def _sas(object_key: str, *, ttl: int, read: bool, write: bool) -> str:
            return (
                f"https://example.blob.core.windows.net/conformance/{object_key}"
                f"?sv=fake&sp={'r' if read else 'cw'}&ttl={ttl}"
            )

        be._sas_url = _sas  # type: ignore[method-assign]
        return be


class TestAzureStreamingUsesBlocks:
    def test_streaming_stages_and_commits(self) -> None:
        svc = _FakeServiceClient()
        be = AzureBlobBackend(
            container="c",
            account_name="a",
            account_key="k",
            service_client=svc,
        )
        payload = b"abcdefghijklmnopqrstuvwxyz" * 100
        size, digest = be.put_object_streaming(
            "stream.bin",
            io.BytesIO(payload),
            part_size=64,
        )
        assert size == len(payload)
        assert digest == hashlib.sha256(payload).hexdigest()
        assert svc.store["stream.bin"] == payload
