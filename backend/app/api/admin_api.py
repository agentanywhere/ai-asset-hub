"""Admin catalogue utilities (aggregated archive view).

Registers ``GET /admin/archived`` (full URL ``{api_v1_prefix}/admin/archived``).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from fastapi import Depends

from app.api._asset_router import AssetTypeConfig
from app.api.asset_configs import (
    APPLICATION_CONFIG,
    ARTIFACT_CONFIG,
    DATASET_CONFIG,
    MODEL_CONFIG,
    MODULE_CONFIG,
    PROMPT_CONFIG,
    TOOL_CONFIG,
)
from app.core.catalog_access import catalog_access_predicate
from app.core.database import get_db
from app.core.security import require_roles
from app.core.tenancy import catalog_asset_scope
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.models import Role, User
from app.schemas.applications_schema import ApplicationRead
from app.schemas.artifacts_schema import ArtifactRead
from app.schemas.datasets_schema import DatasetRead
from app.schemas.models_schema import ModelRead
from app.schemas.module_hub_schema import ModuleRead
from app.schemas.prompts_schema import PromptRead
from app.schemas.tools_schema import ToolRead

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    route_class=CommitBeforeResponseRoute,
)


class ArchivedAssetsResponse(BaseModel):
    models: list[ModelRead]
    datasets: list[DatasetRead]
    prompts: list[PromptRead]
    applications: list[ApplicationRead]
    tools: list[ToolRead]
    artifacts: list[ArtifactRead]
    modules: list[ModuleRead]


_ARCHIVE_SPECS: tuple[tuple[str, AssetTypeConfig], ...] = (
    ("models", MODEL_CONFIG),
    ("datasets", DATASET_CONFIG),
    ("prompts", PROMPT_CONFIG),
    ("applications", APPLICATION_CONFIG),
    ("tools", TOOL_CONFIG),
    ("artifacts", ARTIFACT_CONFIG),
    ("modules", MODULE_CONFIG),
)


def _archived_visibility_predicate(cfg: AssetTypeConfig, user: User):
    """Mirror ``_access`` from ``build_asset_router`` with include_archived=True."""
    asset_model = cfg.asset_model
    archived_col = getattr(asset_model, "archived_at", None)
    if archived_col is None:
        return None

    if not cfg.use_catalog_access_predicate:
        visibility = catalog_asset_scope(
            asset_model.organization_id,
            asset_model.project_id,
            user,
        )
    else:
        kwargs: dict[str, Any] = {"include_archived": True}
        kwargs["archived_at_column"] = archived_col
        if cfg.public_column is not None:
            kwargs["public_column"] = cfg.public_column
        visibility = catalog_access_predicate(
            asset_model.organization_id,
            asset_model.project_id,
            asset_model.id,
            asset_model.approval_status,
            cfg.name,
            user,
            **kwargs,
        )

    return and_(visibility, archived_col.is_not(None))


async def _list_archived_for_type(
    cfg: AssetTypeConfig,
    db: AsyncSession,
    user: User,
) -> list[Any]:
    predicate = _archived_visibility_predicate(cfg, user)
    if predicate is None:
        return []
    asset_model = cfg.asset_model
    read_schema = cfg.read_schema
    opts = []
    if cfg.version_model is not None and hasattr(asset_model, cfg.versions_relationship):
        opts.append(selectinload(getattr(asset_model, cfg.versions_relationship)))
    rows = (
        await db.execute(
            select(asset_model)
            .options(*opts)
            .where(predicate)
            .order_by(asset_model.archived_at.desc())
        )
    ).scalars().all()
    return [read_schema.model_validate(row) for row in rows]


@router.get("/archived", response_model=ArchivedAssetsResponse)
async def list_archived_assets(
    db: AsyncSession = Depends(get_db),
    user: User = require_roles(Role.ADMIN),
):
    payload: dict[str, list[Any]] = {}
    for key, cfg in _ARCHIVE_SPECS:
        payload[key] = await _list_archived_for_type(cfg, db, user)
    return ArchivedAssetsResponse(**payload)
