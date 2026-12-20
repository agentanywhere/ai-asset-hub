"""Integration tests for module version Ed25519 verify-signature API."""
import base64
import hashlib
import uuid

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.integration.helpers import admin_headers


@pytest.mark.integration
async def test_module_verify_signature_happy_path(client):
    h = await admin_headers(client)
    name = f"sig-mod-{uuid.uuid4().hex[:8]}"
    cr = await client.post(
        "/api/v1/modules",
        json={
            "name": name,
            "description": "signature test",
            "owner": "qa",
            "tags": ["sig"],
            "org_scope": "org-a",
            "project_scope": "p1",
            "visibility": "private",
        },
        headers=h,
    )
    assert cr.status_code == 201, cr.text
    mid = cr.json()["id"]

    vr = await client.post(
        f"/api/v1/modules/{mid}/versions",
        json={"version": "0.0.1", "changelog": "test"},
        headers=h,
    )
    assert vr.status_code == 201, vr.text
    vid = vr.json()["id"]

    pkg = b"\x89PNG\r\n\x1a\nminimal-bytes-for-sha256"
    files = {"file": ("pkg.bin", pkg, "application/octet-stream")}
    up = await client.post(
        f"/api/v1/modules/{mid}/versions/{vid}/upload",
        headers=h,
        files=files,
    )
    if up.status_code >= 500:
        pytest.skip("Object storage unavailable for module upload integration test")
    assert up.status_code == 200, up.text

    checksum = hashlib.sha256(pkg).hexdigest()

    priv = Ed25519PrivateKey.generate()
    pub_pem = (
        priv.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    message = f"sha256:{checksum}".encode("utf-8")
    sig_b64 = base64.b64encode(priv.sign(message)).decode("ascii")

    patch_r = await client.patch(
        f"/api/v1/modules/{mid}/versions/{vid}/supply-chain",
        headers=h,
        json={"signature_b64": sig_b64, "signing_key_id": "test-key"},
    )
    assert patch_r.status_code == 200, patch_r.text

    vf = await client.post(
        f"/api/v1/modules/{mid}/versions/{vid}/verify-signature",
        headers=h,
        json={"public_key_pem": pub_pem, "algorithm": "ed25519"},
    )
    assert vf.status_code == 200, vf.text
    body = vf.json()
    assert body["valid"] is True
    assert body["message"] == message.decode("utf-8")


@pytest.mark.integration
async def test_module_verify_signature_rejects_non_ed25519_algorithm(client):
    h = await admin_headers(client)
    name = f"sig-mod-{uuid.uuid4().hex[:8]}"
    cr = await client.post(
        "/api/v1/modules",
        json={
            "name": name,
            "description": "sig algo test",
            "owner": "qa",
            "tags": ["sig"],
            "org_scope": "org-a",
            "project_scope": "p1",
            "visibility": "private",
        },
        headers=h,
    )
    assert cr.status_code == 201, cr.text
    mid = cr.json()["id"]
    vr = await client.post(
        f"/api/v1/modules/{mid}/versions",
        json={"version": "1.0.0", "changelog": "x"},
        headers=h,
    )
    assert vr.status_code == 201, vr.text
    vid = vr.json()["id"]

    priv = Ed25519PrivateKey.generate()
    pub_pem = (
        priv.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )

    bad = await client.post(
        f"/api/v1/modules/{mid}/versions/{vid}/verify-signature",
        headers=h,
        json={"public_key_pem": pub_pem, "algorithm": "rsa-pss"},
    )
    assert bad.status_code == 400
