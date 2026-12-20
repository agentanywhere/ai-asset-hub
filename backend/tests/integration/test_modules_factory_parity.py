"""Module factory parity without weakening the bespoke approval workflow."""

from __future__ import annotations

import base64
import hashlib
import uuid

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.integration.helpers import admin_headers


pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:10]


def _problem(response) -> dict:
    detail = response.json().get("detail", {})
    assert isinstance(detail, dict), response.text
    return detail


async def _module_version(client, headers):
    created = await client.post(
        "/api/v1/modules",
        headers=headers,
        json={"name": f"factory-module-{_uid()}", "description": "factory parity"},
    )
    assert created.status_code == 201, created.text
    module_id = created.json()["id"]
    version = await client.post(
        f"/api/v1/modules/{module_id}/versions",
        headers=headers,
        json={"version": f"v-{_uid()}", "changelog": "factory parity"},
    )
    assert version.status_code == 201, version.text
    return module_id, version.json()


def test_openapi_separates_factory_and_legacy_parameter_names():
    from app.main import app

    paths = app.openapi()["paths"]
    standard = "/api/v1/modules/{asset_id}/versions/{version_id}"
    assert {"get", "delete", "patch"} <= set(paths[standard])
    assert "post" in paths[f"{standard}/lifecycle"]
    assert "post" in paths[f"{standard}/content/upload"]
    assert "get" in paths[f"{standard}/content/download-url"]

    legacy = "/api/v1/modules/{module_id}/versions/{version_id}"
    for suffix, method in {
        "approve": "post",
        "reject": "post",
        "supply-chain": "patch",
        "verify-signature": "post",
        "upload": "post",
        "download-url": "get",
    }.items():
        assert method in paths[f"{legacy}/{suffix}"]

    model_extension = (
        "/api/v1/models/{asset_id}/versions/{version_id}/content/external-uri"
    )
    assert "post" in paths[model_extension]
    assert not any(
        path.startswith("/api/v1/models/{model_id}") for path in paths
    )


async def test_module_factory_patch_detail_and_draft_delete(client):
    headers = await admin_headers(client)
    module_id, version = await _module_version(client, headers)

    patched = await client.patch(
        f"/api/v1/modules/{module_id}",
        headers=headers,
        json={"description": "patched through factory"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["description"] == "patched through factory"

    detail = await client.get(
        f"/api/v1/modules/{module_id}/versions/{version['id']}",
        headers=headers,
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == version["id"]

    deleted = await client.delete(
        f"/api/v1/modules/{module_id}/versions/{version['id']}",
        headers=headers,
    )
    assert deleted.status_code == 204, deleted.text


async def test_pending_approval_blocks_factory_lifecycle_publish(client):
    headers = await admin_headers(client)
    module_id, version = await _module_version(client, headers)

    response = await client.post(
        f"/api/v1/modules/{module_id}/versions/{version['id']}/lifecycle",
        headers=headers,
        json={"status": "published"},
    )

    assert response.status_code == 409, response.text
    assert _problem(response)["code"] == "module.approval_required"


async def test_factory_content_change_invalidates_module_approval(client):
    from app.core.database import AsyncSessionLocal
    from app.models.module_hub import ModuleVersion

    headers = await admin_headers(client)
    module_id, version = await _module_version(client, headers)
    async with AsyncSessionLocal() as db:
        persisted = await db.get(ModuleVersion, version["id"])
        assert persisted is not None
        persisted.publish_status = "approved"
        persisted.lifecycle_status = "published"
        await db.commit()

    attached = await client.post(
        (
            f"/api/v1/modules/{module_id}/versions/{version['id']}"
            "/content/external-uri"
        ),
        headers=headers,
        json={"uri": "s3://module-registry/packages/factory-module.tgz"},
    )
    assert attached.status_code == 200, attached.text
    assert attached.json()["publish_status"] == "pending_approval"
    assert attached.json()["lifecycle_status"] == "draft"


async def test_unapproved_download_refused_on_legacy_and_factory_routes(
    client, monkeypatch
):
    from app.api import modules_api

    headers = await admin_headers(client)
    module_id, version = await _module_version(client, headers)
    calls = []
    delegated = modules_api.attach_uploaded

    async def _spy_attach(*args, **kwargs):
        calls.append(kwargs)
        return await delegated(*args, **kwargs)

    monkeypatch.setattr(modules_api, "attach_uploaded", _spy_attach)
    package = b"pending-module-package-" + uuid.uuid4().bytes
    uploaded = await client.post(
        f"/api/v1/modules/{module_id}/versions/{version['id']}/upload",
        headers=headers,
        files={"file": ("module.tgz", package, "application/gzip")},
    )
    assert uploaded.status_code == 200, uploaded.text
    assert calls and calls[0]["asset_type"] == "module"
    assert calls[0]["asset_id"] == module_id
    assert uploaded.json()["checksum_sha256"] == hashlib.sha256(package).hexdigest()
    assert uploaded.json()["storage_path"].startswith(
        f"modules/{module_id}/versions/{version['id']}/"
    )

    legacy = await client.get(
        f"/api/v1/modules/{module_id}/versions/{version['id']}/download-url",
        headers=headers,
    )
    factory = await client.get(
        (
            f"/api/v1/modules/{module_id}/versions/{version['id']}"
            "/content/download-url"
        ),
        headers=headers,
    )
    assert legacy.status_code == 403, legacy.text
    assert factory.status_code == 403, factory.text
    assert _problem(factory)["code"] == "module.not_approved"


async def test_supply_chain_and_verify_signature_remain_available(client):
    headers = await admin_headers(client)
    module_id, version = await _module_version(client, headers)
    package = b"signed-module-package-" + uuid.uuid4().bytes
    uploaded = await client.post(
        f"/api/v1/modules/{module_id}/versions/{version['id']}/upload",
        headers=headers,
        files={"file": ("signed.tgz", package, "application/gzip")},
    )
    assert uploaded.status_code == 200, uploaded.text

    checksum = hashlib.sha256(package).hexdigest()
    private_key = Ed25519PrivateKey.generate()
    message = f"sha256:{checksum}".encode()
    signature = base64.b64encode(private_key.sign(message)).decode()
    public_key = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode()
    )

    supplied = await client.patch(
        (
            f"/api/v1/modules/{module_id}/versions/{version['id']}"
            "/supply-chain"
        ),
        headers=headers,
        json={"signature_b64": signature, "signing_key_id": "factory-test-key"},
    )
    assert supplied.status_code == 200, supplied.text

    verified = await client.post(
        (
            f"/api/v1/modules/{module_id}/versions/{version['id']}"
            "/verify-signature"
        ),
        headers=headers,
        json={"public_key_pem": public_key, "algorithm": "ed25519"},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["valid"] is True
    assert verified.json()["message"] == message.decode()
