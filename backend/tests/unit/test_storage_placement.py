"""Per-version storage placement resolution and edition boundary."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.storage.placement import (
    apply_storage_placement,
    require_placement_allowed,
    resolve_storage_placement,
)
from app.core.storage.s3 import S3Backend


def _version(**overrides):
    values = {
        "storage_backend": None,
        "storage_bucket": None,
        "storage_region": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_null_placement_falls_back_to_deployment_default(monkeypatch):
    backend = SimpleNamespace(container="deployment-container")
    configured = SimpleNamespace(
        default_storage_backend="azure",
        minio_bucket="unused",
        azure_blob_container="deployment-container",
    )
    with (
        patch("app.core.storage.placement.get_settings", return_value=configured),
        patch(
            "app.core.storage.placement.get_storage_backend",
            return_value=backend,
        ) as resolve,
    ):
        placement = resolve_storage_placement(_version())

    resolve.assert_called_once_with("azure")
    assert placement.backend is backend
    assert placement.backend_name == "azure"
    assert placement.bucket == "deployment-container"
    assert placement.region is None


def test_s3_version_resolves_its_bucket_and_region():
    registered = S3Backend(bucket="deployment-bucket", client=MagicMock())
    with patch(
        "app.core.storage.placement.get_storage_backend",
        return_value=registered,
    ):
        placement = resolve_storage_placement(
            _version(
                storage_backend="s3",
                storage_bucket="customer-bucket",
                storage_region="ap-south-1",
            )
        )

    assert isinstance(placement.backend, S3Backend)
    assert placement.backend.bucket == "customer-bucket"
    assert placement.backend.region == "ap-south-1"


def test_community_refuses_non_default_per_version_backend(monkeypatch):
    monkeypatch.setattr(settings, "edition", "community")
    monkeypatch.setattr(settings, "default_storage_backend", "s3")

    with pytest.raises(HTTPException) as exc:
        require_placement_allowed({"storage_backend": "azure"})

    assert exc.value.status_code == 403


def test_community_allows_explicit_deployment_default(monkeypatch):
    monkeypatch.setattr(settings, "edition", "community")
    monkeypatch.setattr(settings, "default_storage_backend", "s3")
    monkeypatch.setattr(settings, "minio_bucket", "aihub")
    version = _version()

    apply_storage_placement(
        version,
        {
            "storage_backend": "s3",
            "storage_bucket": "aihub",
            "storage_region": None,
        },
    )

    assert version.storage_backend == "s3"
    assert version.storage_bucket == "aihub"


def test_module_level_default_delegates_honour_configured_backend():
    from app.core import storage

    configured = SimpleNamespace(default_storage_backend="azure")
    backend = MagicMock()
    with (
        patch("app.core.storage.get_settings", return_value=configured),
        patch("app.core.storage.get_storage_backend", return_value=backend) as resolve,
    ):
        assert storage._default_backend() is backend

    resolve.assert_called_once_with("azure")


def test_retrieval_worker_uses_shared_version_resolver():
    from app.workers import retrieval

    version = _version(
        storage_backend="azure",
        storage_bucket="customer-container",
        storage_region="centralindia",
    )
    backend = MagicMock()
    with patch(
        "app.workers.retrieval.resolve_storage_backend",
        return_value=backend,
    ) as resolve:
        assert retrieval._backend_for_version(version) is backend

    resolve.assert_called_once_with(version)
