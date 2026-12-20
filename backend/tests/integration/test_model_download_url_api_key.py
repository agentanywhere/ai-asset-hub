"""Model content download-url authenticated by API key (cross-host path)."""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import uuid
from urllib.parse import urlparse

import httpx
import pytest

from app.core.config import settings

pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:10]


def _is_externally_reachable_host(hostname: str) -> tuple[bool, str]:
    """Heuristic: loopback / docker-DNS names are not reachable from a remote pod."""
    host = (hostname or "").strip().lower().rstrip(".")
    if not host:
        return False, "empty hostname in presigned URL"
    if host in {"localhost", "seaweedfs", "minio", "azurite", "host.docker.internal"}:
        return False, f"hostname {host!r} is only reachable inside the Hub network"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip.is_private or ip.is_link_local:
            return False, f"address {host} is loopback/private/link-local"
    except ValueError:
        pass
    # Docker Compose service names rarely contain a dot.
    if "." not in host:
        return False, f"hostname {host!r} looks like docker-internal DNS"
    try:
        socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return False, f"hostname {host!r} does not resolve outside: {exc}"
    return True, f"hostname {host!r} resolves and is not loopback/private"


@pytest.fixture
def minio_on_host(monkeypatch):
    """Use the compose host port when tests execute outside Docker."""
    import os

    from minio import Minio

    from app.core import storage

    if settings.minio_endpoint in {"minio:9000", "seaweedfs:9000", "localhost:9000", "localhost:9010"}:
        host = os.environ.get("MINIO_ENDPOINT", "localhost:19010")
        monkeypatch.setattr(settings, "minio_endpoint", host)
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
        pytest.skip(f"MinIO required for model download-url test: {exc}")


async def test_model_download_url_via_api_key_and_report_reachability(
    client, minio_on_host
):
    """GET /models/{id}/versions/{vid}/content/download-url with X-API-Key.

    Reports whether the returned URL is usable from outside the Hub network.
    Does not add a new endpoint.
    """
    from app.core.storage import remove_object

    login = await client.post(
        "/api/v1/auth/login",
        data={
            "username": settings.admin_email,
            "password": settings.admin_password,
        },
    )
    assert login.status_code == 200, login.text
    bearer = {"Authorization": f"Bearer {login.json()['access_token']}"}

    created_key = await client.post(
        "/api/v1/auth/api-keys",
        headers=bearer,
        json={"name": f"sovereign-dl-{_uid()}"},
    )
    assert created_key.status_code == 201, created_key.text
    api_key = created_key.json()["key"]
    assert api_key
    key_headers = {"X-API-Key": api_key}

    model = await client.post(
        "/api/v1/models",
        headers=bearer,
        json={"name": f"model-dl-{_uid()}"},
    )
    assert model.status_code == 201, model.text
    model_id = model.json()["id"]

    version = await client.post(
        f"/api/v1/models/{model_id}/versions",
        headers=bearer,
        json={"version": f"v-{_uid()}"},
    )
    assert version.status_code == 201, version.text
    version_id = version.json()["id"]

    payload = b"model-weights-" + uuid.uuid4().bytes
    route = f"/api/v1/models/{model_id}/versions/{version_id}/content"
    uploaded = await client.post(
        f"{route}/upload",
        headers=bearer,
        files={"file": ("weights.bin", payload, "application/octet-stream")},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["checksum_sha256"] == hashlib.sha256(payload).hexdigest()

    try:
        download = await client.get(f"{route}/download-url", headers=key_headers)
        assert download.status_code == 200, download.text
        url = download.json()["url"]
        assert isinstance(url, str) and url.startswith("http")

        parsed = urlparse(url)
        external, reason = _is_externally_reachable_host(parsed.hostname or "")
        # Always print so the wave / battery log captures the reachability answer.
        print(
            f"MODEL_DOWNLOAD_URL_EXTERNAL_REACHABLE={external} "
            f"host={parsed.hostname!r} reason={reason}"
        )

        async with httpx.AsyncClient(timeout=30.0) as external_client:
            fetched = await external_client.get(url)
        assert fetched.status_code == 200, fetched.text
        assert fetched.content == payload
    finally:
        remove_object(body["storage_path"])
