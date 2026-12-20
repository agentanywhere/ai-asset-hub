"""Legal-hold purge refusal across all seven catalogue types (CS-014 / P0)."""
from __future__ import annotations

import io
import uuid

import pytest

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.storage import put_object, remove_object, stat_object
from app.models.governance_extensions import LegalHold
from app.models.organization import Organization
from tests.integration.helpers import admin_headers


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        settings.edition != "enterprise",
        reason="Legal holds are supplied by the Commercial plugin",
    ),
]

ASSET_CONFIGS = [
    pytest.param(
        {
            "route": "/api/v1/models",
            "resource_type": "model",
            "create": lambda s: {"name": f"hold-model-{s}", "description": "legal hold"},
            "create_version": lambda v: {"version": v, "framework": "pytorch"},
            "uploadable": True,
        },
        id="model",
    ),
    pytest.param(
        {
            "route": "/api/v1/datasets",
            "resource_type": "dataset",
            "create": lambda s: {"name": f"hold-dataset-{s}", "description": "legal hold"},
            "create_version": lambda v: {"version": v},
            "uploadable": True,
        },
        id="dataset",
    ),
    pytest.param(
        {
            "route": "/api/v1/prompts",
            "resource_type": "prompt",
            "create": lambda s: {"name": f"hold-prompt-{s}", "description": "legal hold"},
            "create_version": lambda v: {"version": v, "template": "Hello {{ name }}"},
            "uploadable": False,
        },
        id="prompt",
    ),
    pytest.param(
        {
            "route": "/api/v1/applications",
            "resource_type": "application",
            "create": lambda s: {"name": f"hold-app-{s}", "description": "legal hold"},
            "create_version": lambda v: {"version": v},
            "uploadable": True,
        },
        id="application",
    ),
    pytest.param(
        {
            "route": "/api/v1/tools",
            "resource_type": "tool",
            "create": lambda s: {"name": f"hold-tool-{s}", "description": "legal hold"},
            "create_version": lambda v: {"version": v},
            "uploadable": True,
        },
        id="tool",
    ),
    pytest.param(
        {
            "route": "/api/v1/artifacts",
            "resource_type": "artifact",
            "create": lambda s: {"name": f"hold-artifact-{s}", "description": "legal hold"},
            "create_version": lambda v: {"version": v},
            "uploadable": True,
        },
        id="artifact",
    ),
    pytest.param(
        {
            "route": "/api/v1/modules",
            "resource_type": "module",
            "create": lambda s: {"name": f"hold-module-{s}", "description": "legal hold"},
            "create_version": lambda v: {"version": v},
            "uploadable": True,
        },
        id="module",
    ),
]


def _uid() -> str:
    return uuid.uuid4().hex[:10]


def _problem(response) -> dict:
    detail = response.json().get("detail", {})
    assert isinstance(detail, dict), response.text
    return detail


@pytest.fixture
def minio_on_host(monkeypatch):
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
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"MinIO required for legal-hold purge test: {exc}")


@pytest.fixture(autouse=True)
def _enterprise_for_governance(monkeypatch):
    monkeypatch.setattr(settings, "edition", "enterprise")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "off")


async def _bind_org(asset_table: str, asset_id: str, org_id: str) -> None:
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        await db.execute(
            text(f"UPDATE {asset_table} SET organization_id = :org WHERE id = :id"),
            {"org": org_id, "id": asset_id},
        )
        await db.commit()


async def _ensure_org(org_id: str) -> None:
    async with AsyncSessionLocal() as db:
        existing = await db.get(Organization, org_id)
        if existing is None:
            db.add(
                Organization(
                    id=org_id,
                    name=f"Hold org {org_id[:8]}",
                    slug=f"hold-{org_id[:8]}",
                )
            )
            await db.commit()


async def _place_hold(org_id: str, resource_type: str, resource_id: str) -> str:
    hold_id = str(uuid.uuid4())
    await _ensure_org(org_id)
    async with AsyncSessionLocal() as db:
        db.add(
            LegalHold(
                id=hold_id,
                organization_id=org_id,
                scope_type="resource",
                resource_type=resource_type,
                resource_id=resource_id,
                reason="CS-014 legal hold purge fixture",
                active=True,
            )
        )
        await db.commit()
    return hold_id


async def _release_hold(hold_id: str) -> None:
    async with AsyncSessionLocal() as db:
        hold = await db.get(LegalHold, hold_id)
        assert hold is not None
        hold.active = False
        await db.commit()


async def _attach_package(client, headers, cfg, asset_id: str, version_id: str) -> str:
    payload = b"legal-hold-package-" + uuid.uuid4().bytes
    uploaded = await client.post(
        f"{cfg['route']}/{asset_id}/versions/{version_id}/content/upload",
        headers=headers,
        files={"file": ("pkg.bin", payload, "application/octet-stream")},
        params={"replace": "true"},
    )
    assert uploaded.status_code == 200, uploaded.text
    path = uploaded.json()["storage_path"]
    assert path
    return path


async def _attach_prompt_object(asset_id: str, version_id: str) -> str:
    """Prompts keep inline text; plant a dedicated object for MinIO assertions."""
    key = f"prompts/{asset_id}/versions/{version_id}/hold-fixture.bin"
    put_object(key, io.BytesIO(b"prompt-hold-object"), 17)
    from sqlalchemy import text

    async with AsyncSessionLocal() as db:
        await db.execute(
            text(
                """
                UPDATE prompt_versions
                SET content_kind = 'uploaded',
                    storage_path = :path,
                    inline_content = NULL,
                    file_size = 17,
                    content_type = 'application/octet-stream'
                WHERE id = :id
                """
            ),
            {"path": key, "id": version_id},
        )
        await db.commit()
    return key


ASSET_TABLE = {
    "model": "model_assets",
    "dataset": "dataset_assets",
    "prompt": "prompt_assets",
    "application": "application_assets",
    "tool": "tool_assets",
    "artifact": "artifact_assets",
    "module": "module_assets",
}


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_legal_hold_blocks_purge_and_keeps_objects(client, cfg, minio_on_host):
    headers = await admin_headers(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]

    version = await client.post(
        f"{cfg['route']}/{asset_id}/versions",
        json=cfg["create_version"](f"v-{suffix}"),
        headers=headers,
    )
    assert version.status_code == 201, version.text
    version_id = version.json()["id"]

    if cfg["uploadable"]:
        object_key = await _attach_package(client, headers, cfg, asset_id, version_id)
    else:
        object_key = await _attach_prompt_object(asset_id, version_id)

    org_id = str(uuid.uuid4())
    await _ensure_org(org_id)
    await _bind_org(ASSET_TABLE[cfg["resource_type"]], asset_id, org_id)
    hold_id = await _place_hold(org_id, cfg["resource_type"], asset_id)

    archived = await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)
    assert archived.status_code == 204, archived.text

    refused = await client.delete(f"{cfg['route']}/{asset_id}/purge", headers=headers)
    assert refused.status_code == 409, refused.text
    assert _problem(refused)["code"] == "governance.legal_hold"

    size, _etag = stat_object(object_key)
    assert size > 0

    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        from app.models.audit_unified import AuditEvent

        rows = (
            await db.execute(
                select(AuditEvent).where(
                    AuditEvent.action == f"{cfg['resource_type']}.purge_refused",
                    AuditEvent.resource_id == asset_id,
                )
            )
        ).scalars().all()
        assert rows, "legal-hold purge refusal must be audited"
        assert any(
            (row.details or {}).get("code") == "governance.legal_hold" for row in rows
        )

    await _release_hold(hold_id)
    purged = await client.delete(f"{cfg['route']}/{asset_id}/purge", headers=headers)
    assert purged.status_code == 204, purged.text

    with pytest.raises(FileNotFoundError):
        stat_object(object_key)

    # Cleanup if assert failed mid-way earlier; ignore missing keys.
    try:
        remove_object(object_key)
    except Exception:  # noqa: BLE001
        pass


@pytest.mark.parametrize("cfg", ASSET_CONFIGS)
async def test_purge_as_editor_returns_403(client, cfg):
    headers = await admin_headers(client)
    suffix = _uid()
    created = await client.post(cfg["route"], json=cfg["create"](suffix), headers=headers)
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]
    await client.delete(f"{cfg['route']}/{asset_id}", headers=headers)

    email = f"editor-purge-{_uid()}@example.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "pw-test-12345", "role": "editor"},
        headers=headers,
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "pw-test-12345"},
    )
    assert login.status_code == 200, login.text
    editor_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    refused = await client.delete(
        f"{cfg['route']}/{asset_id}/purge", headers=editor_headers
    )
    assert refused.status_code == 403, refused.text
