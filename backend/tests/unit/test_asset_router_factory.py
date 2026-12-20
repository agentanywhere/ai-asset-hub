"""Unit tests for the asset router factory."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.api._asset_router import AssetTypeConfig, build_asset_router
from app.api.asset_configs import (
    MODEL_CONFIG,
    _filter_model_patch_data,
    _validate_model_patch,
)
from app.models import Role
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _route_paths(router) -> list[str]:
    """Return route paths relative to the router prefix."""
    prefix = router.prefix or ""
    return [r.path[len(prefix):] or "/" for r in router.routes]


def _full_paths(router) -> list[str]:
    return [r.path for r in router.routes]


class TestBuildAssetRouter:
    def test_model_config_prefix(self):
        assert MODEL_CONFIG.prefix == "/models"

    def test_model_config_emits_list_route(self):
        router = build_asset_router(MODEL_CONFIG)
        paths = _route_paths(router)
        # List endpoint is at the root of the router prefix
        assert "" in paths or "/" in paths

    def test_model_config_emits_crud_paths(self):
        router = build_asset_router(MODEL_CONFIG)
        paths = _route_paths(router)
        assert any("{asset_id}" in p and p.count("/") == 1 for p in paths), paths
        assert MODEL_CONFIG.patch_schema is not None

    def test_model_config_emits_versions_paths(self):
        router = build_asset_router(MODEL_CONFIG)
        paths = _route_paths(router)
        assert any("versions" in p and "{asset_id}" in p for p in paths), paths
        assert any("versions/{version_id}" in p for p in paths), paths

    def test_model_config_emits_content_paths(self):
        router = build_asset_router(MODEL_CONFIG)
        paths = _route_paths(router)
        assert any("content/upload" in p for p in paths), paths
        assert any("download-url" in p for p in paths), paths

    def test_model_config_emits_archive_restore(self):
        router = build_asset_router(MODEL_CONFIG)
        paths = _route_paths(router)
        assert any("restore" in p for p in paths), paths

    def test_content_routes_false_skips_upload(self):
        from app.api.asset_configs import PROMPT_CONFIG

        router = build_asset_router(PROMPT_CONFIG)
        paths = _route_paths(router)
        assert not any("content/upload" in p for p in paths), paths

    def test_no_version_model_skips_version_routes(self):
        """A minimal config without a version model should not emit version paths."""
        from app.models.model_asset import ModelAsset
        from app.schemas.models_schema import ModelCreate, ModelRead

        async def _create(db, body, user):  # pragma: no cover - route map only
            raise RuntimeError("unused")

        cfg = AssetTypeConfig(
            name="bare",
            prefix="/bare",
            tags=["bare"],
            asset_model=ModelAsset,
            read_schema=ModelRead,
            create_schema=ModelCreate,
            create_asset=_create,
        )
        router = build_asset_router(cfg)
        paths = _route_paths(router)
        assert not any("versions" in p for p in paths), paths

    def test_router_mounts_into_app(self):
        app = FastAPI()
        router = build_asset_router(MODEL_CONFIG)
        app.include_router(router, prefix="/api/v1")
        client = TestClient(app, raise_server_exceptions=False)
        # Without a DB the endpoint returns 500, but the route is registered.
        resp = client.get("/api/v1/models")
        assert resp.status_code != 404


@pytest.mark.asyncio
async def test_model_patch_strips_is_public_for_non_platform_admin():
    data = {"is_public": True, "description": "allowed"}
    user = SimpleNamespace(role=Role.EDITOR, organization_id="org-1")

    await _filter_model_patch_data(data, user)

    assert data == {"description": "allowed"}


@pytest.mark.asyncio
async def test_model_patch_keeps_is_public_for_platform_admin():
    data = {"is_public": True}
    user = SimpleNamespace(role=Role.ADMIN, organization_id=None)

    await _filter_model_patch_data(data, user)

    assert data == {"is_public": True}


@pytest.mark.asyncio
async def test_model_patch_runs_policy_quota_and_assignment_checks(monkeypatch):
    import app.api.asset_configs as configs

    policy = AsyncMock()
    quota = AsyncMock()
    assignment = AsyncMock()
    monkeypatch.setattr(configs, "validate_asset_policy", policy)
    monkeypatch.setattr(configs, "ensure_project_catalog_quota_on_reassign", quota)
    monkeypatch.setattr(configs, "ensure_project_assignable", assignment)

    db = AsyncMock()
    user = SimpleNamespace(role=Role.EDITOR, organization_id="org-1")
    asset = SimpleNamespace(
        id="model-1",
        name="old",
        organization_id="org-1",
        project_id="project-old",
        license="Apache-2.0",
        data_sensitivity="internal",
        export_controlled=False,
    )
    data = {
        "license": "MIT",
        "data_sensitivity": "confidential",
        "export_controlled": True,
        "project_id": "project-new",
    }

    await _validate_model_patch(db, asset, data, user)

    policy.assert_awaited_once_with(
        db,
        organization_id="org-1",
        license_value="MIT",
        data_sensitivity="confidential",
        export_controlled=True,
    )
    quota.assert_awaited_once_with(
        db,
        "org-1",
        "project-new",
        "project-old",
    )
    assignment.assert_awaited_once_with(
        db,
        user,
        "project-new",
        "org-1",
    )
