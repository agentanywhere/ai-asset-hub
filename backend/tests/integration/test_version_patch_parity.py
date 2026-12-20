"""Uniform version metadata PATCH contract across all seven asset types."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.audit_unified import AuditEvent
from app.models.application_asset import ApplicationVersion
from app.models.artifact_asset import ArtifactVersion
from app.models.dataset_asset import DatasetVersion
from app.models.model_asset import ModelVersion
from app.models.module_hub import ModuleVersion
from app.models.prompt_asset import PromptVersion
from app.models.tool_asset import ToolVersion


pytestmark = pytest.mark.integration

ASSET_TYPES = [
    "models",
    "datasets",
    "prompts",
    "applications",
    "tools",
    "artifacts",
    "modules",
]

VERSION_MODELS = {
    "models": ModelVersion,
    "datasets": DatasetVersion,
    "prompts": PromptVersion,
    "applications": ApplicationVersion,
    "tools": ToolVersion,
    "artifacts": ArtifactVersion,
    "modules": ModuleVersion,
}


def _uid() -> str:
    return uuid.uuid4().hex[:10]


def _asset_payload(asset_type: str, suffix: str) -> dict:
    singular = asset_type.removesuffix("s")
    return {"name": f"{singular}-version-patch-{suffix}"}


def _version_payload(asset_type: str, version: str) -> dict:
    payload: dict = {"version": version, "changelog": "initial"}
    if asset_type == "prompts":
        payload["template"] = "Hello {{ name }}"
    return payload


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


async def _user_headers(client, admin_headers, role: str) -> tuple[dict[str, str], str]:
    suffix = _uid()
    email = f"version-patch-{role}-{suffix}@example.com"
    password = "VersionPatchTest123!"
    registered = await client.post(
        "/api/v1/auth/register",
        headers=admin_headers,
        json={"email": email, "password": password, "role": role},
    )
    assert registered.status_code == 201, registered.text
    logged_in = await client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": password},
    )
    assert logged_in.status_code == 200, logged_in.text
    return (
        {"Authorization": f"Bearer {logged_in.json()['access_token']}"},
        registered.json()["id"],
    )


async def _create_asset_version(client, headers, asset_type: str) -> tuple[str, str]:
    suffix = _uid()
    route = f"/api/v1/{asset_type}"
    created = await client.post(
        route,
        headers=headers,
        json=_asset_payload(asset_type, suffix),
    )
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]
    version = await client.post(
        f"{route}/{asset_id}/versions",
        headers=headers,
        json=_version_payload(asset_type, f"patch-{suffix}"),
    )
    assert version.status_code == 201, version.text
    return asset_id, version.json()["id"]


async def _mark_published(asset_type: str, version_id: str) -> None:
    async with AsyncSessionLocal() as db:
        version = await db.get(VERSION_MODELS[asset_type], version_id)
        assert version is not None
        version.lifecycle_status = "published"
        await db.commit()


@pytest.fixture(autouse=True)
def _stable_community_scope(monkeypatch):
    """Keep parity cases independent of the operator's local edition settings."""
    monkeypatch.setattr(settings, "edition", "community")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "off")


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_draft_changelog_as_editor_persists_and_audits(client, asset_type):
    admin = await _admin_headers(client)
    editor, editor_id = await _user_headers(client, admin, "editor")
    asset_id, version_id = await _create_asset_version(client, admin, asset_type)
    route = f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}"

    response = await client.patch(
        route,
        headers=editor,
        json={"changelog": "corrected changelog"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["changelog"] == "corrected changelog"
    async with AsyncSessionLocal() as db:
        persisted = await db.get(VERSION_MODELS[asset_type], version_id)
        assert persisted is not None
        assert persisted.changelog == "corrected changelog"
        audit = (
            await db.execute(
                select(AuditEvent).where(
                    AuditEvent.action == f"{asset_type.removesuffix('s')}.version.update",
                    AuditEvent.resource_id == asset_id,
                    AuditEvent.actor_user_id == editor_id,
                )
            )
        ).scalar_one_or_none()
        assert audit is not None
        assert audit.details["version_id"] == version_id
        assert audit.details["fields"] == ["changelog"]


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_version_as_viewer_returns_403(client, asset_type):
    admin = await _admin_headers(client)
    viewer, _ = await _user_headers(client, admin, "viewer")
    asset_id, version_id = await _create_asset_version(client, admin, asset_type)

    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}",
        headers=viewer,
        json={"changelog": "viewer must not write"},
    )

    assert response.status_code == 403, response.text


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_version_string_returns_immutable_conflict(client, asset_type):
    admin = await _admin_headers(client)
    asset_id, version_id = await _create_asset_version(client, admin, asset_type)

    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}",
        headers=admin,
        json={"version": "renamed"},
    )

    assert response.status_code == 409, response.text
    assert _problem(response)["code"] == "version.string_immutable"
    assert _problem(response)["field"] == "version"


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_framework_on_published_version_returns_immutable_conflict(
    client, asset_type
):
    admin = await _admin_headers(client)
    asset_id, version_id = await _create_asset_version(client, admin, asset_type)
    await _mark_published(asset_type, version_id)

    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}",
        headers=admin,
        json={"framework": "should-not-change"},
    )

    assert response.status_code == 409, response.text
    assert _problem(response)["code"] == "version.immutable_after_publish"
    assert _problem(response)["field"] == "framework"


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_changelog_on_published_version_succeeds(client, asset_type):
    admin = await _admin_headers(client)
    asset_id, version_id = await _create_asset_version(client, admin, asset_type)
    await _mark_published(asset_type, version_id)

    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}",
        headers=admin,
        json={"changelog": "published correction"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["changelog"] == "published correction"


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_metadata_on_published_version_succeeds(client, asset_type):
    admin = await _admin_headers(client)
    asset_id, version_id = await _create_asset_version(client, admin, asset_type)
    await _mark_published(asset_type, version_id)

    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}",
        headers=admin,
        json={"metadata": {"corrected": True}},
    )

    assert response.status_code == 200, response.text
    async with AsyncSessionLocal() as db:
        persisted = await db.get(VERSION_MODELS[asset_type], version_id)
        assert persisted is not None
        assert persisted.metadata_ == {"corrected": True}


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_content_field_uses_content_route_conflict(client, asset_type):
    admin = await _admin_headers(client)
    asset_id, version_id = await _create_asset_version(client, admin, asset_type)

    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}",
        headers=admin,
        json={"storage_path": "must/not/be/patched"},
    )

    assert response.status_code == 409, response.text
    assert (
        _problem(response)["code"]
        == "version.content_fields_use_content_routes"
    )
    assert _problem(response)["field"] == "storage_path"


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
@pytest.mark.skipif(
    settings.edition != "enterprise",
    reason="Cross-tenant version isolation is supplied by the Commercial plugin",
)
async def test_patch_another_tenants_version_returns_404(
    client, asset_type, monkeypatch
):
    monkeypatch.setattr(settings, "edition", "enterprise")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "organization")
    monkeypatch.setattr(settings, "tenant_admin_bypass", True)
    admin = await _admin_headers(client)

    org_ids = []
    for label in ("a", "b"):
        response = await client.post(
            "/api/v1/enterprise/organizations",
            headers=admin,
            json={"name": f"Patch Org {label.upper()}", "slug": f"patch-{label}-{_uid()}"},
        )
        assert response.status_code == 201, response.text
        org_ids.append(response.json()["id"])

    editors = []
    for org_id in org_ids:
        headers, user_id = await _user_headers(client, admin, "editor")
        assigned = await client.patch(
            f"/api/v1/enterprise/users/{user_id}",
            headers=admin,
            json={"organization_id": org_id},
        )
        assert assigned.status_code == 200, assigned.text
        editors.append(headers)

    asset_id, version_id = await _create_asset_version(
        client, editors[1], asset_type
    )
    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{version_id}",
        headers=editors[0],
        json={"changelog": "cross-tenant write"},
    )

    assert response.status_code == 404, response.text


@pytest.mark.parametrize("asset_type", ASSET_TYPES)
async def test_patch_nonexistent_version_returns_404(client, asset_type):
    admin = await _admin_headers(client)
    asset_id, _ = await _create_asset_version(client, admin, asset_type)

    response = await client.patch(
        f"/api/v1/{asset_type}/{asset_id}/versions/{uuid.uuid4()}",
        headers=admin,
        json={"changelog": "missing"},
    )

    assert response.status_code == 404, response.text
    assert _problem(response)["code"] == "version.not_found"
