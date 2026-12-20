"""Storage backend matrix: same suite against MinIO (s3), Azurite (azure) and a local directory (filesystem).

One command (from repo root, with emulators up)::

    ./scripts/run_storage_matrix.sh

Or::

    pytest backend/tests/integration/test_storage_backend_matrix.py -v

The ``filesystem`` leg needs no service: it runs against a temporary directory,
and its presigned URLs are served by the Hub API itself (exercised in-process
through the real app with ``TestClient``).

Points the suite at the three places the backends genuinely differ:

1. Pre-authorised URLs (S3 presign vs Azure SAS) — intended op only; expired refused
   with clock control (no sleep).
2. Unknown-length streaming — byte-identical reassembly + checksum; abandoned upload
   leaves no readable object.
3. Customer-managed keys — pointer applied where the platform can prove it; missing /
   invalid fails loudly. Azurite has no CMK: those cases are **named skips**, never
   silent absences and never passes.

Every live assertion here runs against an **emulator** (MinIO or Azurite) unless the
operator points the same module at a real Azure account via the runbook in
``scripts/run_storage_matrix.sh`` and ``docs/EXTENDING.md``.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Iterator
from unittest.mock import MagicMock

import httpx
import pytest

from app.core.storage.azure_blob import (
    AZURITE_ACCOUNT_KEY,
    AZURITE_ACCOUNT_NAME,
    AzureBlobBackend,
)
from app.core.storage.base import (
    StorageBackend,
    StorageConfigurationError,
    StorageError,
    StorageObjectNotFoundError,
)
from app.core.storage.filesystem import FilesystemBackend
from app.core.storage.s3 import S3Backend
from tests.helpers.azurite_sas_expiry import maybe_skip_azurite_sas_expiry_relaxed
from tests.unit.test_storage_contract import StorageBackendConformanceSuite

pytestmark = pytest.mark.integration

# ---------------------------------------------------------------------------
# Fixtures — one parametrised backend factory
# ---------------------------------------------------------------------------


def _uid() -> str:
    return uuid.uuid4().hex[:12]


def _azurite_endpoint() -> str | None:
    return os.environ.get("AZURE_BLOB_ENDPOINT") or os.environ.get("AZURITE_BLOB_ENDPOINT")


def _require_azurite() -> AzureBlobBackend:
    endpoint = _azurite_endpoint()
    if not endpoint:
        pytest.skip(
            "Azurite not configured (set AZURE_BLOB_ENDPOINT). "
            "Use ./scripts/run_storage_matrix.sh or export from docker-compose.test.yml "
            "(host port 11000)."
        )
    conn = (
        "DefaultEndpointsProtocol=http;"
        f"AccountName={AZURITE_ACCOUNT_NAME};"
        f"AccountKey={AZURITE_ACCOUNT_KEY};"
        f"BlobEndpoint={endpoint};"
    )
    os.environ.setdefault("AIHUB_AZURITE_CONN", conn)
    try:
        from azure.storage.blob import BlobServiceClient

        client = BlobServiceClient.from_connection_string(conn)
        list(client.list_containers(results_per_page=1))
    except Exception as exc:
        pytest.skip(f"Azurite not reachable at {endpoint}: {exc}")
    return AzureBlobBackend(
        container=os.environ.get("AZURE_BLOB_CONTAINER", "aihub-matrix"),
        account_name=AZURITE_ACCOUNT_NAME,
        credential_reference="AIHUB_AZURITE_CONN",
        blob_endpoint=endpoint,
        account_key=AZURITE_ACCOUNT_KEY,
    )


def _require_minio(monkeypatch: pytest.MonkeyPatch) -> S3Backend:
    from minio import Minio

    from app.core.config import settings

    endpoint = settings.minio_endpoint
    # Host-side pytest against the test stack publishes MinIO on 19010.
    if endpoint in {"minio:9000", "seaweedfs:9000", "localhost:9000"}:
        host_port = os.environ.get("MINIO_ENDPOINT", "localhost:19010")
        monkeypatch.setattr(settings, "minio_endpoint", host_port)
        endpoint = host_port
    try:
        client = Minio(
            endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        client.bucket_exists(settings.minio_bucket)
    except Exception as exc:
        pytest.skip(f"MinIO not reachable at {endpoint}: {exc}")
    backend = S3Backend()
    backend.ensure_bucket()
    return backend


def _filesystem_backend(tmp_path, monkeypatch: pytest.MonkeyPatch) -> FilesystemBackend:
    """A real store in a temporary directory, wired so the API's presigned routes serve it."""
    from app.core.config import get_settings, settings

    root = tmp_path / "filesystem-store"
    for target in {id(settings): settings, id(get_settings()): get_settings()}.values():
        monkeypatch.setattr(target, "filesystem_root", str(root))
        monkeypatch.setattr(target, "filesystem_min_free_bytes", 0)
    backend = FilesystemBackend()
    backend.ensure_bucket()
    return backend


@contextlib.contextmanager
def _http_client(backend: StorageBackend) -> Iterator[httpx.Client]:
    """An HTTP client that reaches wherever ``backend``'s presigned URLs point.

    S3 and Azure URLs go to the emulator over the network. Filesystem URLs name
    the Hub API, so they are sent to the real app in-process. The TestClient is
    not entered as a context manager: that would run the app lifespan, which is
    not what is under test here.
    """
    if isinstance(backend, FilesystemBackend):
        from fastapi.testclient import TestClient

        from app.main import app

        client = TestClient(app, raise_server_exceptions=False)
        try:
            yield client
        finally:
            client.close()
        return
    with httpx.Client(timeout=30.0) as client:
        yield client


@pytest.fixture(
    params=["s3", "azure", "filesystem"],
    ids=["backend=s3", "backend=azure", "backend=filesystem"],
)
def matrix_backend(request, monkeypatch: pytest.MonkeyPatch, tmp_path) -> Iterator[StorageBackend]:
    """Yield a live backend for each matrix target."""
    name = request.param
    if name == "s3":
        backend = _require_minio(monkeypatch)
    elif name == "azure":
        backend = _require_azurite()
    else:
        backend = _filesystem_backend(tmp_path, monkeypatch)
    yield backend


class TestMatrixConformance(StorageBackendConformanceSuite):
    """Shared seven-operation conformance, once per backend."""

    @pytest.fixture
    def backend(self, matrix_backend: StorageBackend) -> StorageBackend:
        return matrix_backend


# ---------------------------------------------------------------------------
# 1. Pre-authorised URLs
# ---------------------------------------------------------------------------


class TestMatrixPresignedUrls:
    def test_download_url_grants_get_refuses_put(
        self, matrix_backend: StorageBackend
    ) -> None:
        key = f"__matrix__/presign-dl-{_uid()}.bin"
        payload = b"presign-download-" + _uid().encode()
        matrix_backend.put_object(key, io.BytesIO(payload), len(payload))
        try:
            url = matrix_backend.get_presigned_download_url(key, expires_seconds=300)
            with _http_client(matrix_backend) as client:
                got = client.get(url)
                assert got.status_code == 200, got.text
                assert got.content == payload
                put = client.put(url, content=b"should-not-write")
                assert put.status_code in {400, 403, 405}, (
                    f"download URL must not authorise PUT; got {put.status_code}: {put.text[:200]}"
                )
        finally:
            matrix_backend.remove_object(key)

    def test_upload_url_grants_put_refuses_get(
        self, matrix_backend: StorageBackend
    ) -> None:
        key = f"__matrix__/presign-ul-{_uid()}.bin"
        payload = b"presign-upload-" + _uid().encode()
        url = matrix_backend.get_presigned_upload_url(key, expires_seconds=300)
        try:
            headers = {"Content-Type": "application/octet-stream"}
            # Azure Block Blob PUT via SAS requires the blob-type header.
            if isinstance(matrix_backend, AzureBlobBackend):
                headers["x-ms-blob-type"] = "BlockBlob"
            with _http_client(matrix_backend) as client:
                put = client.put(url, content=payload, headers=headers)
                assert put.status_code in {200, 201}, put.text
                get = client.get(url)
                assert get.status_code in {400, 403, 405}, (
                    f"upload URL must not authorise GET; got {get.status_code}: {get.text[:200]}"
                )
            size, _ = matrix_backend.stat_object(key)
            assert size == len(payload)
            rebuilt = b"".join(matrix_backend.iter_object_chunks(key))
            assert rebuilt == payload
        finally:
            matrix_backend.remove_object(key)

    def test_expired_url_is_refused_without_sleep(
        self, matrix_backend: StorageBackend, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Control the signing clock; do not sleep waiting for TTL."""
        key = f"__matrix__/presign-exp-{_uid()}.bin"
        payload = b"expired-" + _uid().encode()
        matrix_backend.put_object(key, io.BytesIO(payload), len(payload))
        try:
            past = datetime(2020, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

            if isinstance(matrix_backend, AzureBlobBackend):
                import app.core.storage.azure_blob as az_mod

                class _FrozenDateTime(datetime):
                    @classmethod
                    def now(cls, tz=None):  # noqa: ANN001
                        if tz is not None:
                            return past.astimezone(tz)
                        return past.replace(tzinfo=None)

                monkeypatch.setattr(az_mod, "datetime", _FrozenDateTime)
                url = matrix_backend.get_presigned_download_url(key, expires_seconds=60)
            elif isinstance(matrix_backend, FilesystemBackend):
                import app.core.storage.filesystem as fs_mod

                # Sign as of 2020; the API checks against the real clock.
                with monkeypatch.context() as signing_clock:
                    signing_clock.setattr(fs_mod, "_now", lambda: past.timestamp())
                    url = matrix_backend.get_presigned_download_url(key, expires_seconds=60)
            else:
                # MinIO resolves region with a live call; patching utcnow globally
                # skews that call. Pass request_date to the same client method the
                # adapter uses so expiry is clock-controlled without sleeping.
                client = matrix_backend._client()
                url = client.presigned_get_object(
                    matrix_backend._bucket,
                    key,
                    expires=timedelta(seconds=60),
                    request_date=past,
                )

            with _http_client(matrix_backend) as client:
                resp = client.get(url)
            maybe_skip_azurite_sas_expiry_relaxed(matrix_backend, resp.status_code)
            assert resp.status_code in {400, 403}, (
                f"expired URL must be refused; got {resp.status_code}: {resp.text[:300]}"
            )
        finally:
            matrix_backend.remove_object(key)


# ---------------------------------------------------------------------------
# 2. Unknown-length streaming
# ---------------------------------------------------------------------------


class _FailAfter(io.RawIOBase):
    """Yield ``good`` then raise — simulates a mid-stream abort."""

    def __init__(self, good: bytes, exc: BaseException) -> None:
        self._good = good
        self._pos = 0
        self._exc = exc
        self._raised = False

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if self._pos < len(self._good):
            if size is None or size < 0:
                chunk = self._good[self._pos :]
            else:
                chunk = self._good[self._pos : self._pos + size]
            self._pos += len(chunk)
            return chunk
        if not self._raised:
            self._raised = True
            raise self._exc
        return b""


class TestMatrixStreaming:
    @staticmethod
    def _part_and_payload(backend: StorageBackend) -> tuple[int, bytes]:
        # MinIO multipart requires part_size >= 5 MiB; Azure block size can be smaller.
        if isinstance(backend, S3Backend):
            part = 5 * 1024 * 1024
            payload = os.urandom(part + 256 * 1024)  # force >1 part
        else:
            part = 32 * 1024
            payload = os.urandom(256 * 1024)
        return part, payload

    def test_streaming_reassembly_matches_checksum(
        self, matrix_backend: StorageBackend
    ) -> None:
        key = f"__matrix__/stream-ok-{_uid()}.bin"
        part, payload = self._part_and_payload(matrix_backend)
        try:
            size, digest = matrix_backend.put_object_streaming(
                key,
                io.BytesIO(payload),
                part_size=part,
            )
            assert size == len(payload)
            assert digest == hashlib.sha256(payload).hexdigest()
            rebuilt = b"".join(
                matrix_backend.iter_object_chunks(key, chunk_size=64 * 1024)
            )
            assert rebuilt == payload
            assert hashlib.sha256(rebuilt).hexdigest() == digest
        finally:
            matrix_backend.remove_object(key)

    def test_abandoned_streaming_leaves_no_readable_object(
        self, matrix_backend: StorageBackend
    ) -> None:
        key = f"__matrix__/stream-abandon-{_uid()}.bin"
        part, _ = self._part_and_payload(matrix_backend)
        # Enough bytes for at least one full part read, then abort.
        good = os.urandom(min(part, 64 * 1024) if isinstance(matrix_backend, AzureBlobBackend) else part)
        stream = _FailAfter(good, RuntimeError("simulated upstream abort"))
        with pytest.raises((StorageError, RuntimeError, OSError, ValueError)):
            matrix_backend.put_object_streaming(
                key,
                stream,
                part_size=part,
            )
        with pytest.raises(StorageObjectNotFoundError):
            matrix_backend.stat_object(key)
        # Soft-clean any orphaned multipart state the backend may leave.
        matrix_backend.remove_object(key)


# ---------------------------------------------------------------------------
# 3. Customer-managed keys
# ---------------------------------------------------------------------------


class TestMatrixCustomerManagedKeys:
    def test_invalid_reference_fails_loudly_not_silent_plaintext(
        self, matrix_backend: StorageBackend, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        key = f"__matrix__/cmk-bad-{_uid()}.bin"
        payload = b"must-not-land-unencrypted"

        if isinstance(matrix_backend, FilesystemBackend):
            # No key management on a local directory: any reference is refused
            # outright rather than written as plaintext.
            with pytest.raises(StorageConfigurationError, match="customer-managed key"):
                matrix_backend.put_object(
                    key,
                    io.BytesIO(payload),
                    len(payload),
                    kms_key_reference="arn:aws:kms:us-east-1:123456789012:key/deadbeef",
                )
        elif isinstance(matrix_backend, AzureBlobBackend):
            monkeypatch.setattr(
                "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
                True,
            )
            with pytest.raises(StorageConfigurationError, match="cannot drive Azure|Key Vault|32 bytes|base64"):
                matrix_backend.put_object(
                    key,
                    io.BytesIO(payload),
                    len(payload),
                    kms_key_reference="arn:aws:kms:us-east-1:123456789012:key/deadbeef",
                )
        else:
            monkeypatch.setattr(
                "app.core.storage.s3.settings.minio_sse_kms_enabled",
                True,
            )
            # A store with no KMS provider must refuse SSE-KMS at the wire (MinIO
            # without KES: an S3 error; SeaweedFS: HTTP 500, which the client
            # retries and the adapter maps to StorageUnavailableError) and must
            # not leave a readable object.
            with pytest.raises(StorageError):
                matrix_backend.put_object(
                    key,
                    io.BytesIO(payload),
                    len(payload),
                    kms_key_reference="arn:aws:kms:us-east-1:123456789012:key/not-configured",
                )

        with pytest.raises(StorageObjectNotFoundError):
            matrix_backend.stat_object(key)
        matrix_backend.remove_object(key)

    def test_missing_reference_with_cmk_enabled_does_not_claim_encryption(
        self, matrix_backend: StorageBackend, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Empty org pointer with CMK flag on must not pretend encryption applied.

        Soft-ignore matches the documented flag-off path; we assert the write is
        plaintext (no SSE/CPK headers requested) via a spy, not a silent 'pass'.
        """
        key = f"__matrix__/cmk-missing-{_uid()}.bin"
        payload = b"plaintext-when-no-org-key"

        if isinstance(matrix_backend, FilesystemBackend):
            matrix_backend.put_object(key, io.BytesIO(payload), len(payload), kms_key_reference=None)
        elif isinstance(matrix_backend, AzureBlobBackend):
            monkeypatch.setattr(
                "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
                True,
            )
            cpk = matrix_backend._customer_provided_key(None)
            assert cpk is None
            matrix_backend.put_object(key, io.BytesIO(payload), len(payload), kms_key_reference=None)
        else:
            monkeypatch.setattr(
                "app.core.storage.s3.settings.minio_sse_kms_enabled",
                True,
            )
            assert matrix_backend._sse(None) is None
            matrix_backend.put_object(key, io.BytesIO(payload), len(payload), kms_key_reference=None)

        try:
            size, _ = matrix_backend.stat_object(key)
            assert size == len(payload)
        finally:
            matrix_backend.remove_object(key)

    def test_cmk_key_pointer_applied(
        self, matrix_backend: StorageBackend, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Prove the org key pointer is handed to the SDK — or name the skip."""
        if isinstance(matrix_backend, FilesystemBackend):
            pytest.skip(
                "skip_filesystem_cmk_not_supported: the filesystem backend has no key "
                "management and refuses any kms_key_reference (asserted by "
                "test_invalid_reference_fails_loudly_not_silent_plaintext and "
                "tests/unit/test_filesystem_backend.py)."
            )
        if isinstance(matrix_backend, AzureBlobBackend):
            pytest.skip(
                "skip_azurite_cmk_not_emulated: Azurite does not implement "
                "customer-managed / customer-provided encryption. CPK application "
                "against a real Azure Storage account is documented in "
                "docs/EXTENDING.md and covered by unit spies "
                "in tests/unit/test_azure_blob_backend.py."
            )

        # S3 / MinIO without a configured KES cannot prove SSE-KMS at rest.
        # Assert the adapter *requests* SseKMS when the flag and reference are set.
        monkeypatch.setattr(
            "app.core.storage.s3.settings.minio_sse_kms_enabled",
            True,
        )
        sse = matrix_backend._sse("arn:aws:kms:us-east-1:123456789012:key/matrix-test")
        if sse is None:
            pytest.fail("SSE-KMS enabled with a non-empty reference must build SseKMS")
        # Spy put_object to confirm sse reaches the client without needing live KES.
        client = MagicMock()
        monkeypatch.setattr(matrix_backend, "_client", lambda: client)
        monkeypatch.setattr(matrix_backend, "ensure_bucket", lambda: None)
        key = f"__matrix__/cmk-applied-{_uid()}.bin"
        payload = b"sse-kms-spy"
        # MinIO will raise because MagicMock isn't a real put — catch and inspect call.
        try:
            matrix_backend.put_object(
                key,
                io.BytesIO(payload),
                len(payload),
                kms_key_reference="arn:aws:kms:us-east-1:123456789012:key/matrix-test",
            )
        except Exception:
            pass
        assert client.put_object.called, "S3 put_object must be invoked"
        kwargs = client.put_object.call_args.kwargs
        assert kwargs.get("sse") is not None, (
            "kms_key_reference must be applied as SSE-KMS on put when "
            "minio_sse_kms_enabled is true"
        )


class TestMatrixCmkUnitSpiesAzure:
    """Azure CPK application spy (no Azurite CMK). Runs in the matrix module so
    ``-k storage`` / wave smoke picks it up beside the live backends."""

    def test_azure_cpk_passed_to_upload_blob(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "app.core.storage.azure_blob.settings.azure_blob_customer_managed_keys_enabled",
            True,
        )
        raw = b"\x42" * 32
        ref = base64.b64encode(raw).decode("ascii")
        blob = MagicMock()
        svc = MagicMock()
        svc.get_blob_client.return_value = blob
        backend = AzureBlobBackend(
            container="c",
            account_name="a",
            account_key="k",
            service_client=svc,
        )
        backend.ensure_container = lambda: None  # type: ignore[method-assign]
        backend.put_object("k", io.BytesIO(b"x"), 1, kms_key_reference=ref)
        assert blob.upload_blob.called
        assert blob.upload_blob.call_args.kwargs.get("cpk") is not None
