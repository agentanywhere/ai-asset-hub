"""Helm chart renders values the API's startup guard accepts (H1, H2).

Before this fix the chart defaulted CORS_ORIGINS to "*" and MINIO_ACCESS_KEY to
"minioadmin" (both refused at API startup), had no way to supply the custody
signing key, and pointed the frontend's server-side API URL at localhost.

Needs the ``helm`` binary (``HELM`` env var or on PATH) and PyYAML; skipped
otherwise.
"""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.config import Settings
from app.core.startup_checks import validate_runtime_configuration
from tests.repository_root import find_repository_root

yaml = pytest.importorskip("yaml")

HELM = os.environ.get("HELM") or shutil.which("helm")
pytestmark = pytest.mark.skipif(not HELM, reason="helm binary not available")

ROOT = find_repository_root(Path(__file__).resolve()) or Path(__file__).resolve().parents[3]
CHART = ROOT / "deploy" / "helm" / "ai-asset-hub"
EXAMPLE = CHART / "values.example.yaml"

SECRETS = {
    "secrets.secretKey": "a" * 64,
    "secrets.adminPassword": "admin-password-for-test",
    "postgresql.auth.password": "pg-password-for-test",
    "minio.rootUser": "hub-test",
    "minio.rootPassword": "minio-password-for-test",
}


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


_KEY = Ed25519PrivateKey.generate()
SIGNING = {
    "signing.privateKeyB64url": _b64url(
        _KEY.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    ),
    "signing.publicKeyB64url": _b64url(
        _KEY.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    ),
    "signing.kid": "test-2026",
}


def _render(values: dict[str, str], *, example: bool = True) -> subprocess.CompletedProcess:
    cmd = [HELM, "template", "hub", str(CHART)]
    if example:
        cmd += ["-f", str(EXAMPLE)]
    for k, v in values.items():
        cmd += ["--set", f"{k}={v}"]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def _docs(values: dict[str, str], **kw) -> list[dict]:
    out = _render(values, **kw)
    assert out.returncode == 0, out.stderr
    return [d for d in yaml.safe_load_all(out.stdout) if d]


def _find(docs, kind, suffix):
    for d in docs:
        if d["kind"] == kind and d["metadata"]["name"].endswith(suffix):
            return d
    raise AssertionError(f"no {kind} *{suffix}")


def _api_env(docs) -> dict[str, object]:
    """Effective API env: the app Secret (envFrom) plus the container env."""
    secret = _find(docs, "Secret", "-app")["stringData"]
    container = _find(docs, "Deployment", "-api")["spec"]["template"]["spec"]["containers"][0]
    env: dict[str, object] = dict(secret)
    for item in container.get("env", []):
        env[item["name"]] = item.get("value", item.get("valueFrom"))
    return env


def test_bare_chart_refuses_with_a_message():
    out = _render({}, example=False)
    assert out.returncode != 0
    assert "minio.rootUser" in out.stderr or "secrets.secretKey" in out.stderr


def test_minimal_install_env_passes_the_api_startup_guard():
    docs = _docs({**SECRETS, **SIGNING})
    env = _api_env(docs)
    assert env["CORS_ORIGINS"] == "http://localhost:9000"
    plain = {k.lower(): v for k, v in env.items() if isinstance(v, str)}
    plain["hub_signing_key_b64url"] = SIGNING["signing.privateKeyB64url"]
    plain["hub_public_key_b64url"] = SIGNING["signing.publicKeyB64url"]
    settings = Settings(**plain, testing=False, debug=False, allow_insecure_defaults=False)
    validate_runtime_configuration(settings)  # raises RuntimeError on refusal


def test_wildcard_cors_and_minioadmin_fail_at_render_time():
    out = _render({**SECRETS, "api.env.corsOrigins": "*"})
    assert out.returncode != 0 and "wildcard" in out.stderr
    out = _render({**SECRETS, "minio.rootUser": "minioadmin"})
    assert out.returncode != 0 and "minioadmin" in out.stderr


def test_signing_key_values_reach_the_api_from_a_secret():
    docs = _docs({**SECRETS, **SIGNING, "api.replicaCount": "2"})
    secret = _find(docs, "Secret", "-signing")["stringData"]
    assert secret["HUB_SIGNING_KEY_B64URL"] == SIGNING["signing.privateKeyB64url"]
    assert secret["HUB_SIGNING_KID"] == "test-2026"
    env = _api_env(docs)
    for name in ("HUB_SIGNING_KEY_B64URL", "HUB_PUBLIC_KEY_B64URL", "HUB_SIGNING_KID"):
        assert env[name]["secretKeyRef"]["name"] == "hub-ai-asset-hub-signing"


def test_existing_signing_secret_is_referenced_not_created():
    docs = _docs({**SECRETS, "signing.existingSecret": "my-keys"})
    assert not [d for d in docs if d["metadata"]["name"].endswith("-signing")]
    assert _api_env(docs)["HUB_SIGNING_KEY_B64URL"]["secretKeyRef"]["name"] == "my-keys"


def test_generated_key_gets_a_persistent_volume_and_single_replica():
    docs = _docs(SECRETS)
    _find(docs, "PersistentVolumeClaim", "-signing")
    dep = _find(docs, "Deployment", "-api")
    assert dep["spec"]["strategy"]["type"] == "Recreate"
    mounts = dep["spec"]["template"]["spec"]["containers"][0]["volumeMounts"]
    assert mounts[0]["mountPath"] == "/app/.aihub"

    out = _render({**SECRETS, "api.replicaCount": "2"})
    assert out.returncode != 0 and "signing key" in out.stderr
    out = _render({**SECRETS, "signing.persistence.enabled": "false"})
    assert out.returncode != 0


def test_external_s3_store():
    docs = _docs(
        {
            **SECRETS,
            "minio.enabled": "false",
            "s3.endpoint": "s3.example.com",
            "s3.bucket": "hub-bucket",
            "s3.existingSecret": "hub-s3",
        }
    )
    # No bundled object store (SeaweedFS since chart 0.4.0; MinIO before).
    assert not [
        d for d in docs if d["metadata"]["name"].endswith(("-seaweedfs", "-minio"))
    ]
    env = _api_env(docs)
    assert env["MINIO_ENDPOINT"] == "s3.example.com"
    assert env["MINIO_BUCKET"] == "hub-bucket"
    assert env["MINIO_SECURE"] == "true"
    assert env["MINIO_ACCESS_KEY"]["secretKeyRef"]["name"] == "hub-s3"


def test_frontend_api_url_defaults_to_the_in_cluster_service():
    docs = _docs(SECRETS)
    container = _find(docs, "Deployment", "-frontend")["spec"]["template"]["spec"]["containers"][0]
    env = {e["name"]: e["value"] for e in container["env"]}
    in_cluster = "http:" + "//" + "hub-ai-asset-hub-api:8000"
    assert env["NEXT_PUBLIC_API_URL"] == in_cluster
    docs = _docs({**SECRETS, "frontend.nextPublicApiUrl": "http://api:8000"})
    container = _find(docs, "Deployment", "-frontend")["spec"]["template"]["spec"]["containers"][0]
    assert container["env"][0]["value"] == "http://api:8000"


def test_helm_lint_is_clean():
    cmd = [HELM, "lint", str(CHART), "-f", str(EXAMPLE)]
    for k, v in SECRETS.items():
        cmd += ["--set", f"{k}={v}"]
    out = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "[ERROR]" not in out.stdout and "[WARNING]" not in out.stdout


FILESYSTEM = {
    "filesystemStorage.enabled": "true",
    "minio.enabled": "false",
}


def test_default_install_has_no_filesystem_storage():
    docs = _docs({**SECRETS, **SIGNING})
    assert not [d for d in docs if d["metadata"]["name"].endswith("-objects")]
    env = _api_env(docs)
    assert "FILESYSTEM_ROOT" not in env and "DEFAULT_STORAGE_BACKEND" not in env
    dep = _find(docs, "Deployment", "-api")
    assert dep["spec"]["template"]["spec"]["containers"][0]["readinessProbe"]["httpGet"]["path"] == "/api/health"


def test_filesystem_storage_gets_a_kept_rwo_volume_and_passes_the_startup_guard():
    docs = _docs({**SECRETS, **SIGNING, **FILESYSTEM})
    pvc = _find(docs, "PersistentVolumeClaim", "-objects")
    assert pvc["spec"]["accessModes"] == ["ReadWriteOnce"]
    assert pvc["metadata"]["annotations"]["helm.sh/resource-policy"] == "keep"
    assert not [d for d in docs if d["metadata"]["name"].endswith("-seaweedfs")]
    dep = _find(docs, "Deployment", "-api")
    pod = dep["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert dep["spec"]["strategy"]["type"] == "Recreate"
    assert pod["securityContext"]["fsGroup"] == 10001
    assert {"name": "filesystem-storage", "mountPath": "/app/data/objects"} in container["volumeMounts"]
    assert container["readinessProbe"]["httpGet"]["path"] == "/api/health/ready"
    claims = [v["persistentVolumeClaim"]["claimName"] for v in pod["volumes"]]
    assert "hub-ai-asset-hub-objects" in claims
    env = _api_env(docs)
    assert env["DEFAULT_STORAGE_BACKEND"] == "filesystem"
    assert env["FILESYSTEM_ROOT"] == "/app/data/objects"
    assert env["FILESYSTEM_MIN_FREE_BYTES"] == "536870912"
    plain = {k.lower(): v for k, v in env.items() if isinstance(v, str)}
    plain["hub_signing_key_b64url"] = SIGNING["signing.privateKeyB64url"]
    plain["hub_public_key_b64url"] = SIGNING["signing.publicKeyB64url"]
    settings = Settings(**plain, testing=False, debug=False, allow_insecure_defaults=False)
    validate_runtime_configuration(settings)


def test_filesystem_storage_with_the_generated_signing_key_mounts_both_volumes():
    docs = _docs({**SECRETS, **FILESYSTEM})
    mounts = _find(docs, "Deployment", "-api")["spec"]["template"]["spec"]["containers"][0]["volumeMounts"]
    assert {m["mountPath"] for m in mounts} == {"/app/.aihub", "/app/data/objects"}


def test_filesystem_storage_refuses_more_than_one_replica():
    out = _render({**SECRETS, **SIGNING, **FILESYSTEM, "api.replicaCount": "2"})
    assert out.returncode != 0 and "exactly one API replica" in out.stderr


def test_filesystem_storage_refuses_a_relative_mount_path():
    out = _render({**SECRETS, **SIGNING, **FILESYSTEM, "filesystemStorage.mountPath": "data"})
    assert out.returncode != 0 and "absolute" in out.stderr
