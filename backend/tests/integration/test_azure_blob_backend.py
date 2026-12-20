"""Integration tests for AzureBlobBackend against Azurite (no live Azure account).

Requires the cov / test stack Azurite service and env from
``scripts/run_combined_coverage.sh`` (or an equivalent local Azurite).

Customer-managed / customer-provided encryption is **not** exercised here:
Azurite does not faithfully emulate CPK/CMK. Those paths are covered by mocked
unit tests in ``test_azure_blob_backend.py``.
"""

from __future__ import annotations

import hashlib
import io
import os

import pytest

from app.core.storage.azure_blob import (
    AZURITE_ACCOUNT_KEY,
    AZURITE_ACCOUNT_NAME,
    AzureBlobBackend,
)
from app.core.storage.base import StorageBackend, StorageObjectNotFoundError
from tests.unit.test_storage_contract import StorageBackendConformanceSuite

pytestmark = pytest.mark.integration

AZURITE_CONN = (
    "DefaultEndpointsProtocol=http;"
    f"AccountName={AZURITE_ACCOUNT_NAME};"
    f"AccountKey={AZURITE_ACCOUNT_KEY};"
    "BlobEndpoint={endpoint};"
)


def _azurite_endpoint() -> str | None:
    return os.environ.get("AZURE_BLOB_ENDPOINT") or os.environ.get("AZURITE_BLOB_ENDPOINT")


def _require_azurite() -> tuple[str, str]:
    endpoint = _azurite_endpoint()
    if not endpoint:
        pytest.skip(
            "Azurite not configured (set AZURE_BLOB_ENDPOINT). "
            "Combined coverage provisions it via docker-compose.cov.yml."
        )
    # Probe with a lightweight list_containers.
    try:
        from azure.storage.blob import BlobServiceClient

        conn = AZURITE_CONN.format(endpoint=endpoint)
        client = BlobServiceClient.from_connection_string(conn)
        list(client.list_containers(results_per_page=1))
    except Exception as exc:
        pytest.skip(f"Azurite not reachable at {endpoint}: {exc}")
    return endpoint, conn


@pytest.fixture(scope="module")
def azure_backend() -> StorageBackend:
    endpoint, conn = _require_azurite()
    os.environ["AIHUB_AZURITE_CONN"] = conn
    return AzureBlobBackend(
        container=os.environ.get("AZURE_BLOB_CONTAINER", "aihub-azurite"),
        account_name=AZURITE_ACCOUNT_NAME,
        credential_reference="AIHUB_AZURITE_CONN",
        blob_endpoint=endpoint,
        account_key=AZURITE_ACCOUNT_KEY,
    )


class TestAzureAzuriteConformance(StorageBackendConformanceSuite):
    """Full conformance suite against Microsoft Azurite."""

    @pytest.fixture
    def backend(self, azure_backend: StorageBackend) -> StorageBackend:
        return azure_backend


class TestAzureAzuriteExtras:
    def test_streaming_sha256_matches_payload(self, azure_backend: StorageBackend) -> None:
        key = "__azurite__/stream-large.bin"
        payload = os.urandom(256 * 1024)
        size, digest = azure_backend.put_object_streaming(
            key,
            io.BytesIO(payload),
            part_size=32 * 1024,
        )
        assert size == len(payload)
        assert digest == hashlib.sha256(payload).hexdigest()
        rebuilt = b"".join(azure_backend.iter_object_chunks(key, chunk_size=16 * 1024))
        assert rebuilt == payload
        azure_backend.remove_object(key)
        with pytest.raises(StorageObjectNotFoundError):
            azure_backend.stat_object(key)

    def test_sas_download_url_contains_sig(self, azure_backend: StorageBackend) -> None:
        key = "__azurite__/sas.bin"
        azure_backend.put_object(key, io.BytesIO(b"sas"), 3)
        url = azure_backend.get_presigned_download_url(key, expires_seconds=120)
        assert "sig=" in url.lower() or "signature=" in url.lower() or "sv=" in url.lower()
        azure_backend.remove_object(key)
