"""Unit tests for S3Backend SSE-KMS fail-loud and application spy."""

from __future__ import annotations

import io
from unittest.mock import MagicMock

import pytest
from minio.error import S3Error

from app.core.storage.base import StorageConfigurationError, StorageUnavailableError
from app.core.storage.s3 import S3Backend


class TestS3SseKms:
    def test_disabled_flag_ignores_reference(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.core.storage.s3.settings.minio_sse_kms_enabled", False)
        backend = S3Backend()
        assert backend._sse("arn:aws:kms:us-east-1:123:key/x") is None

    def test_enabled_builds_sse_kms(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Regression: MinIO ``SseKMS`` requires an encryption-context dict.

        Before 12 August ``_sse`` called ``SseKMS(ref)`` alone and raised
        ``TypeError``, so BYOK never worked when the flag was on.
        """
        monkeypatch.setattr("app.core.storage.s3.settings.minio_sse_kms_enabled", True)
        from minio.sse import SseKMS

        with pytest.raises(TypeError, match="context"):
            SseKMS("arn:aws:kms:us-east-1:123456789012:key/abcd")
        backend = S3Backend()
        sse = backend._sse("arn:aws:kms:us-east-1:123456789012:key/abcd")
        assert sse is not None
        assert isinstance(sse, SseKMS)

    def test_put_passes_sse_to_client(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.core.storage.s3.settings.minio_sse_kms_enabled", True)
        backend = S3Backend()
        client = MagicMock()
        monkeypatch.setattr(backend, "_client", lambda: client)
        monkeypatch.setattr(backend, "ensure_bucket", lambda: None)
        backend.put_object(
            "k",
            io.BytesIO(b"x"),
            1,
            kms_key_reference="arn:aws:kms:us-east-1:123456789012:key/abcd",
        )
        assert client.put_object.called
        assert client.put_object.call_args.kwargs.get("sse") is not None

    def test_s3_error_on_kms_does_not_leave_success(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("app.core.storage.s3.settings.minio_sse_kms_enabled", True)
        backend = S3Backend()
        client = MagicMock()

        def _boom(*_a, **_k):
            raise S3Error(
                "InvalidArgument",
                "SSE-KMS is not configured",
                "resource",
                "request",
                "host",
                "bucket",
                "obj",
            )

        client.put_object.side_effect = _boom
        monkeypatch.setattr(backend, "_client", lambda: client)
        monkeypatch.setattr(backend, "ensure_bucket", lambda: None)
        with pytest.raises((StorageUnavailableError, StorageConfigurationError, Exception)):
            backend.put_object(
                "k",
                io.BytesIO(b"secret"),
                6,
                kms_key_reference="arn:aws:kms:us-east-1:123456789012:key/missing",
            )


class TestS3TransportErrors:
    """urllib3 failures (retried 5xx, refused connections) stay in the taxonomy."""

    @staticmethod
    def _backend(monkeypatch: pytest.MonkeyPatch, client: MagicMock) -> S3Backend:
        backend = S3Backend()
        monkeypatch.setattr(backend, "_client", lambda: client)
        monkeypatch.setattr(backend, "ensure_bucket", lambda: None)
        return backend

    def test_retried_500_on_put_is_storage_unavailable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from urllib3.exceptions import MaxRetryError, ResponseError

        client = MagicMock()
        client.put_object.side_effect = MaxRetryError(
            None, "/aihub/k", ResponseError("too many 500 error responses")
        )
        backend = self._backend(monkeypatch, client)
        with pytest.raises(StorageUnavailableError, match="transport"):
            backend.put_object("k", io.BytesIO(b"x"), 1)

    def test_refused_connection_on_stat_is_storage_unavailable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from urllib3.exceptions import NewConnectionError

        client = MagicMock()
        client.stat_object.side_effect = NewConnectionError(None, "refused")
        backend = self._backend(monkeypatch, client)
        with pytest.raises(StorageUnavailableError):
            backend.stat_object("k")
