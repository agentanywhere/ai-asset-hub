"""Dataset coverage for the uniform version content surface."""

from __future__ import annotations

import hashlib
import logging
import uuid
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import settings


pytestmark = pytest.mark.integration

# Asset types whose binary/external content routes come from build_asset_router.
# Prompts deliberately keep their text inline.
ASSET_TYPES = ["models", "datasets", "applications", "tools", "artifacts", "modules"]

CONTENT_METHODS = {
    "upload": {"post"},
    "presign-upload": {"post"},
    "commit": {"post"},
    "download-url": {"get"},
    "external-uri": {"post"},
    "verify": {"post"},
    "": {"delete"},
}


def _uid() -> str:
    return uuid.uuid4().hex[:10]


def _problem(response) -> dict:
    detail = response.json().get("detail", {})
    assert isinstance(detail, dict), response.text
    return detail


async def _admin_headers(client) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login",
        data={
            "username": settings.admin_email,
            "password": settings.admin_password,
        },
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _dataset_version(client, headers, *, storage_path: str | None = None):
    created = await client.post(
        "/api/v1/datasets",
        headers=headers,
        json={"name": f"dataset-content-{_uid()}"},
    )
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]
    payload = {"version": f"v-{_uid()}"}
    if storage_path is not None:
        payload["storage_path"] = storage_path
    version = await client.post(
        f"/api/v1/datasets/{asset_id}/versions",
        headers=headers,
        json=payload,
    )
    assert version.status_code == 201, version.text
    return asset_id, version.json()


@pytest.fixture(autouse=True)
def _stable_community_scope(monkeypatch):
    monkeypatch.setattr(settings, "edition", "community")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "off")


@pytest.fixture
def minio_on_host(monkeypatch):
    """Use the compose host port when tests execute outside Docker."""
    from minio import Minio

    from app.core import storage

    if settings.minio_endpoint in {"minio:9000", "seaweedfs:9000"}:
        monkeypatch.setattr(settings, "minio_endpoint", "localhost:9010")
    try:
        client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        client.bucket_exists(settings.minio_bucket)
        storage.ensure_bucket()
    except Exception as exc:
        pytest.skip(f"MinIO required for dataset content test: {exc}")


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
def test_parameterised_content_surface_includes_datasets(asset_type):
    from app.main import app

    paths = app.openapi()["paths"]
    base = (
        f"/api/v1/{asset_type}/{{asset_id}}/versions/"
        "{version_id}/content"
    )
    for suffix, methods in CONTENT_METHODS.items():
        path = f"{base}/{suffix}" if suffix else base
        assert methods <= set(paths.get(path, {})), (
            f"{asset_type} missing {sorted(methods)} {path}"
        )


async def test_dataset_upload_records_checksum_and_download_round_trips(
    client, minio_on_host
):
    from app.core.storage import remove_object

    headers = await _admin_headers(client)
    asset_id, version = await _dataset_version(client, headers)
    payload = b"dataset-content-" + uuid.uuid4().bytes
    route = f"/api/v1/datasets/{asset_id}/versions/{version['id']}/content"

    uploaded = await client.post(
        f"{route}/upload",
        headers=headers,
        files={"file": ("records.csv", payload, "text/csv")},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["content_kind"] == "uploaded"
    assert body["checksum_sha256"] == hashlib.sha256(payload).hexdigest()
    assert body["file_size"] == len(payload)

    try:
        download = await client.get(f"{route}/download-url", headers=headers)
        assert download.status_code == 200, download.text
        async with httpx.AsyncClient() as external:
            fetched = await external.get(download.json()["url"])
        assert fetched.status_code == 200
        assert fetched.content == payload
    finally:
        remove_object(body["storage_path"])


async def test_dataset_external_uri_verify_reports_reachability(
    client, monkeypatch
):
    from app.core import content_service

    monkeypatch.setattr(
        content_service,
        "validate_outbound_url",
        lambda *_args, **_kwargs: None,
    )

    async def _reachable(*_args, **_kwargs):
        return SimpleNamespace(
            status_code=200,
            headers={"content-length": "42", "etag": "dataset-etag"},
        )

    monkeypatch.setattr(content_service, "fetch_validated_url", _reachable)
    headers = await _admin_headers(client)
    asset_id, version = await _dataset_version(client, headers)
    route = f"/api/v1/datasets/{asset_id}/versions/{version['id']}/content"

    attached = await client.post(
        f"{route}/external-uri",
        headers=headers,
        json={
            "uri": "https://data.example.test/loans.csv",
            # Keep pointer semantics for verify-HEAD coverage; custody pull is
            # exercised in test_retrieval_worker.py.
            "custody_mode": "reference",
        },
    )
    assert attached.status_code == 200, attached.text
    assert attached.json()["content_kind"] == "external_uri"

    verified = await client.post(f"{route}/verify", headers=headers)
    assert verified.status_code == 200, verified.text
    assert verified.json() == {
        "ok": True,
        "content_kind": "external_uri",
        "detail": "HEAD 200",
        "http_status": 200,
        "etag": "dataset-etag",
        "content_length": 42,
        "checksum_sha256": None,
        "checksum_match": None,
    }


async def test_dataset_s3_external_uri_is_accepted_and_verifies(client):
    headers = await _admin_headers(client)
    asset_id, version = await _dataset_version(client, headers)
    route = f"/api/v1/datasets/{asset_id}/versions/{version['id']}/content"

    attached = await client.post(
        f"{route}/external-uri",
        headers=headers,
        json={"uri": "s3://data-lake/loans/2026-q2/"},
    )
    assert attached.status_code == 200, attached.text
    assert attached.json()["external_uri"] == "s3://data-lake/loans/2026-q2/"

    verified = await client.post(f"{route}/verify", headers=headers)
    assert verified.status_code == 200, verified.text
    assert verified.json()["ok"] is True
    assert "scheme s3 stored" in verified.json()["detail"]


async def test_dataset_metadata_service_external_uri_is_rejected(client):
    headers = await _admin_headers(client)
    asset_id, version = await _dataset_version(client, headers)
    route = f"/api/v1/datasets/{asset_id}/versions/{version['id']}/content"

    response = await client.post(
        f"{route}/external-uri",
        headers=headers,
        json={"uri": "http://169.254.169.254/"},
    )

    assert response.status_code == 400, response.text
    assert _problem(response)["code"] == "content.invalid_external_uri"
    assert _problem(response)["field"] == "uri"


async def test_legacy_storage_path_is_deprecated_but_retained(
    client, caplog
):
    from app.core.database import AsyncSessionLocal
    from app.models.dataset_asset import DatasetVersion

    headers = await _admin_headers(client)
    legacy = "data-lake/legacy/loans.parquet"
    with caplog.at_level(logging.WARNING, logger="app.api.asset_configs"):
        _asset_id, version = await _dataset_version(
            client, headers, storage_path=legacy
        )

    assert version["content_kind"] == "none"
    assert version["storage_path"] == legacy
    assert version["external_uri"] is None
    assert "storage_path is deprecated" in caplog.text
    async with AsyncSessionLocal() as db:
        persisted = await db.get(DatasetVersion, version["id"])
        assert persisted is not None
        assert persisted.storage_path is None
        assert persisted.legacy_storage_path == legacy

    _asset_id, uri_version = await _dataset_version(
        client,
        headers,
        storage_path="s3://legacy-lake/loans/",
    )
    assert uri_version["content_kind"] == "external_uri"
    assert uri_version["external_uri"] == "s3://legacy-lake/loans/"
    assert uri_version["storage_path"] is None


async def test_dataset_verify_missing_uploaded_object_is_soft_failure(
    client, minio_on_host
):
    from app.core.storage import remove_object

    headers = await _admin_headers(client)
    asset_id, version = await _dataset_version(client, headers)
    route = f"/api/v1/datasets/{asset_id}/versions/{version['id']}/content"
    uploaded = await client.post(
        f"{route}/upload",
        headers=headers,
        files={"file": ("gone.csv", b"delete-me", "text/csv")},
    )
    assert uploaded.status_code == 200, uploaded.text
    remove_object(uploaded.json()["storage_path"])

    verified = await client.post(f"{route}/verify", headers=headers)
    assert verified.status_code == 200, verified.text
    assert verified.json()["ok"] is False
    assert verified.json()["detail"] == "object missing"
