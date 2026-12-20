"""AssetTypeConfig instances and create/patch hooks for the seven catalogue types."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api._asset_router import AssetTypeConfig
from app.api.errors import raise_problem
from app.core.asset_policy import validate_asset_policy
from app.core.catalog_access import resolve_initial_catalog_approval_status
from app.core.content_block import classify_legacy_storage_path
from app.core.org_quotas import (
    ensure_catalog_quota_allows_create,
    ensure_project_catalog_quota_allows_create,
    ensure_project_catalog_quota_on_reassign,
)
from app.core.storage.placement import apply_storage_placement
from app.core.tenancy import (
    ensure_project_assignable,
    resolve_asset_organization_id,
)
from app.models import Role, User
from app.models.application_asset import ApplicationAsset, ApplicationVersion
from app.models.artifact_asset import ArtifactAsset, ArtifactVersion
from app.models.dataset_asset import DatasetAsset, DatasetVersion
from app.models.model_asset import ModelAsset, ModelVersion
from app.models.module_hub import ModuleAsset, ModuleVersion
from app.models.prompt_asset import PromptAsset, PromptVersion
from app.models.tool_asset import ToolAsset, ToolVersion
from app.schemas.applications_schema import (
    ApplicationCreate,
    ApplicationRead,
    ApplicationUpdate,
    ApplicationVersionCreate,
    ApplicationVersionPatch,
    ApplicationVersionRead,
)
from app.schemas.artifacts_schema import (
    ArtifactCreate,
    ArtifactPatch,
    ArtifactRead,
    ArtifactVersionCreate,
    ArtifactVersionPatch,
    ArtifactVersionRead,
)
from app.schemas.datasets_schema import (
    DatasetCreate,
    DatasetPatch,
    DatasetRead,
    DatasetVersionCreate,
    DatasetVersionPatch,
    DatasetVersionRead,
)
from app.schemas.models_schema import (
    ModelCreate,
    ModelPatch,
    ModelRead,
    ModelVersionCreate,
    ModelVersionPatch,
    ModelVersionRead,
)
from app.schemas.module_hub_schema import (
    ModuleCreate,
    ModulePatch,
    ModuleRead,
    ModuleVersionCreate,
    ModuleVersionPatch,
    ModuleVersionRead,
)
from app.schemas.prompts_schema import (
    PromptCreate,
    PromptPatch,
    PromptRead,
    PromptVersionCreate,
    PromptVersionPatch,
    PromptVersionRead,
)
from app.schemas.tools_schema import (
    ToolCreate,
    ToolRead,
    ToolUpdate,
    ToolVersionCreate,
    ToolVersionPatch,
    ToolVersionRead,
)

log = logging.getLogger(__name__)


def _with_storage_placement(version, body):
    apply_storage_placement(version, body)
    return version


async def _name_taken(
    db: AsyncSession,
    model,
    name: str,
    org_id: str | None,
    *,
    exclude_id: str | None = None,
) -> bool:
    q = select(model).where(model.name == name)
    if org_id is not None:
        q = q.where(model.organization_id == org_id)
    else:
        q = q.where(model.organization_id.is_(None))
    if exclude_id is not None:
        q = q.where(model.id != exclude_id)
    return (await db.execute(q)).scalar_one_or_none() is not None


def _is_platform_admin(user: User) -> bool:
    return user.role == Role.ADMIN and user.organization_id is None


# ---------------------------------------------------------------------------
# models
# ---------------------------------------------------------------------------

async def _create_model(db: AsyncSession, body: ModelCreate, user: User) -> ModelAsset:
    org_id = resolve_asset_organization_id(user)
    if await _name_taken(db, ModelAsset, body.name, org_id):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="A model with this name already exists in the organisation",
            field="name",
        )
    await validate_asset_policy(
        db,
        organization_id=org_id,
        license_value=body.license,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
    )
    await ensure_catalog_quota_allows_create(db, org_id)
    await ensure_project_catalog_quota_allows_create(db, org_id, body.project_id)
    await ensure_project_assignable(db, user, body.project_id, org_id)
    approval = await resolve_initial_catalog_approval_status(db, org_id)
    is_public = body.is_public if _is_platform_admin(user) else False
    asset = ModelAsset(
        name=body.name,
        description=body.description,
        owner=body.owner,
        license=body.license,
        tags=body.tags or [],
        model_card=body.model_card,
        organization_id=org_id,
        project_id=body.project_id,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
        jurisdiction=body.jurisdiction,
        data_residency_region=body.data_residency_region,
        sovereignty_class=body.sovereignty_class,
        is_public=is_public,
        approval_status=approval,
    )
    db.add(asset)
    await db.flush()
    if body.initial_version:
        db.add(
            _with_storage_placement(
                ModelVersion(
                model_id=asset.id,
                version=body.initial_version.version,
                changelog=body.initial_version.changelog,
                framework=body.initial_version.framework,
                task=body.initial_version.task,
                metadata_=body.initial_version.metadata,
                ),
                body.initial_version,
            )
        )
        await db.flush()
    return asset


async def _create_model_version(
    db: AsyncSession, asset_id: str, body: ModelVersionCreate, user: User
) -> ModelVersion:
    v = ModelVersion(
        model_id=asset_id,
        version=body.version,
        changelog=body.changelog,
        framework=body.framework,
        task=body.task,
        metadata_=body.metadata,
    )
    apply_storage_placement(v, body)
    db.add(v)
    await db.flush()
    return v


async def _filter_model_patch_data(data: dict, user: User) -> None:
    """Only a platform administrator may change public catalogue visibility."""
    if not _is_platform_admin(user):
        data.pop("is_public", None)


async def _validate_model_patch(
    db: AsyncSession,
    asset: ModelAsset,
    data: dict,
    user: User,
) -> None:
    """Apply model-specific rename, policy and project-quota checks."""
    name = data.get("name")
    if (
        name is not None
        and name != asset.name
        and await _name_taken(
            db,
            ModelAsset,
            name,
            asset.organization_id,
            exclude_id=asset.id,
        )
    ):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="A model with this name already exists in the organisation",
            field="name",
        )

    await validate_asset_policy(
        db,
        organization_id=asset.organization_id,
        license_value=data.get("license", asset.license),
        data_sensitivity=data.get("data_sensitivity", asset.data_sensitivity),
        export_controlled=data.get("export_controlled", bool(asset.export_controlled)),
    )
    if "project_id" in data:
        await ensure_project_catalog_quota_on_reassign(
            db,
            asset.organization_id,
            data["project_id"],
            asset.project_id,
        )
        await ensure_project_assignable(
            db,
            user,
            data["project_id"],
            asset.organization_id,
        )


MODEL_CONFIG = AssetTypeConfig(
    name="model",
    prefix="/models",
    tags=["models"],
    asset_model=ModelAsset,
    read_schema=ModelRead,
    create_schema=ModelCreate,
    patch_schema=ModelPatch,
    version_model=ModelVersion,
    version_read_schema=ModelVersionRead,
    version_create_schema=ModelVersionCreate,
    version_patch_schema=ModelVersionPatch,
    parent_fk_attr="model_id",
    public_column=ModelAsset.is_public,
    create_asset=_create_model,
    create_version=_create_model_version,
    filter_patch_data=_filter_model_patch_data,
    before_patch=_validate_model_patch,
)


# ---------------------------------------------------------------------------
# datasets
# ---------------------------------------------------------------------------

def _classify_deprecated_dataset_storage_path(
    path: str | None,
) -> tuple[str, str | None, str | None]:
    """Return content kind, external URI and retained opaque legacy value."""
    if path is None or not str(path).strip():
        return "none", None, None
    value = str(path).strip()
    log.warning(
        "DatasetVersionCreate.storage_path is deprecated; use the content "
        "upload or external-uri route instead"
    )
    kind, _storage_path, external_uri = classify_legacy_storage_path(value)
    if kind == "external_uri":
        return "external_uri", external_uri, None
    # A plain path does not prove that the Hub owns an uploaded object. Keep it
    # for legacy response compatibility without making it an active source.
    return "none", None, value


async def _create_dataset(db: AsyncSession, body: DatasetCreate, user: User) -> DatasetAsset:
    org_id = resolve_asset_organization_id(user)
    if await _name_taken(db, DatasetAsset, body.name, org_id):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="A dataset with this name already exists in the organisation",
            field="name",
        )
    await validate_asset_policy(
        db,
        organization_id=org_id,
        license_value=None,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
    )
    await ensure_catalog_quota_allows_create(db, org_id)
    await ensure_project_catalog_quota_allows_create(db, org_id, body.project_id)
    await ensure_project_assignable(db, user, body.project_id, org_id)
    approval = await resolve_initial_catalog_approval_status(db, org_id)
    asset = DatasetAsset(
        name=body.name,
        description=body.description,
        owner=body.owner,
        tags=body.tags or [],
        organization_id=org_id,
        project_id=body.project_id,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
        approval_status=approval,
    )
    db.add(asset)
    await db.flush()
    if body.initial_version:
        kind, external_uri, legacy_storage_path = _classify_deprecated_dataset_storage_path(
            body.initial_version.storage_path
        )
        db.add(
            _with_storage_placement(
                DatasetVersion(
                dataset_id=asset.id,
                version=body.initial_version.version,
                changelog=body.initial_version.changelog,
                type_=body.initial_version.type,
                format_=body.initial_version.format,
                content_kind=kind,
                external_uri=external_uri,
                legacy_storage_path=legacy_storage_path,
                metadata_=body.initial_version.metadata,
                ),
                body.initial_version,
            )
        )
        await db.flush()
    return asset


async def _create_dataset_version(
    db: AsyncSession, asset_id: str, body: DatasetVersionCreate, user: User
) -> DatasetVersion:
    kind, external_uri, legacy_storage_path = _classify_deprecated_dataset_storage_path(
        body.storage_path
    )
    v = DatasetVersion(
        dataset_id=asset_id,
        version=body.version,
        changelog=body.changelog,
        type_=body.type,
        format_=body.format,
        content_kind=kind,
        external_uri=external_uri,
        legacy_storage_path=legacy_storage_path,
        metadata_=body.metadata,
    )
    apply_storage_placement(v, body)
    db.add(v)
    await db.flush()
    return v


DATASET_CONFIG = AssetTypeConfig(
    name="dataset",
    prefix="/datasets",
    tags=["datasets"],
    asset_model=DatasetAsset,
    read_schema=DatasetRead,
    create_schema=DatasetCreate,
    patch_schema=DatasetPatch,
    version_model=DatasetVersion,
    version_read_schema=DatasetVersionRead,
    version_create_schema=DatasetVersionCreate,
    version_patch_schema=DatasetVersionPatch,
    parent_fk_attr="dataset_id",
    create_asset=_create_dataset,
    create_version=_create_dataset_version,
    content_routes=True,
)


# ---------------------------------------------------------------------------
# prompts
# ---------------------------------------------------------------------------

async def _create_prompt(db: AsyncSession, body: PromptCreate, user: User) -> PromptAsset:
    org_id = resolve_asset_organization_id(user)
    if await _name_taken(db, PromptAsset, body.name, org_id):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="A prompt with this name already exists in the organisation",
            field="name",
        )
    await validate_asset_policy(
        db,
        organization_id=org_id,
        license_value=None,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
    )
    await ensure_catalog_quota_allows_create(db, org_id)
    await ensure_project_catalog_quota_allows_create(db, org_id, body.project_id)
    await ensure_project_assignable(db, user, body.project_id, org_id)
    approval = await resolve_initial_catalog_approval_status(db, org_id)
    asset = PromptAsset(
        name=body.name,
        description=body.description,
        owner=body.owner,
        tags=body.tags or [],
        organization_id=org_id,
        project_id=body.project_id,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
        approval_status=approval,
    )
    db.add(asset)
    await db.flush()
    if body.initial_version:
        db.add(
            _with_storage_placement(
                PromptVersion(
                prompt_id=asset.id,
                version=body.initial_version.version,
                changelog=body.initial_version.changelog,
                template=body.initial_version.template,
                variables=body.initial_version.variables,
                metadata_=body.initial_version.metadata,
                content_kind="inline",
                inline_content=body.initial_version.template,
                ),
                body.initial_version,
            )
        )
        await db.flush()
    return asset


async def _create_prompt_version(
    db: AsyncSession, asset_id: str, body: PromptVersionCreate, user: User
) -> PromptVersion:
    v = PromptVersion(
        prompt_id=asset_id,
        version=body.version,
        changelog=body.changelog,
        template=body.template,
        variables=body.variables,
        metadata_=body.metadata,
        content_kind="inline",
        inline_content=body.template,
    )
    apply_storage_placement(v, body)
    db.add(v)
    await db.flush()
    return v


PROMPT_CONFIG = AssetTypeConfig(
    name="prompt",
    prefix="/prompts",
    tags=["prompts"],
    asset_model=PromptAsset,
    read_schema=PromptRead,
    create_schema=PromptCreate,
    patch_schema=PromptPatch,
    version_model=PromptVersion,
    version_read_schema=PromptVersionRead,
    version_create_schema=PromptVersionCreate,
    version_patch_schema=PromptVersionPatch,
    version_content_fields={"template"},
    parent_fk_attr="prompt_id",
    create_asset=_create_prompt,
    create_version=_create_prompt_version,
    content_routes=False,  # Prompt text is inline content set when the version is created.
)


# ---------------------------------------------------------------------------
# applications
# ---------------------------------------------------------------------------

async def _create_application(
    db: AsyncSession, body: ApplicationCreate, user: User
) -> ApplicationAsset:
    org_id = resolve_asset_organization_id(user)
    if await _name_taken(db, ApplicationAsset, body.name, org_id):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="An application with this name already exists in the organisation",
            field="name",
        )
    await validate_asset_policy(
        db,
        organization_id=org_id,
        license_value=body.license,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
    )
    await ensure_catalog_quota_allows_create(db, org_id)
    await ensure_project_catalog_quota_allows_create(db, org_id, getattr(body, "project_id", None))
    await ensure_project_assignable(db, user, getattr(body, "project_id", None), org_id)
    approval = await resolve_initial_catalog_approval_status(db, org_id)
    asset = ApplicationAsset(
        name=body.name,
        description=body.description,
        owner=body.owner,
        tags=body.tags or [],
        task=body.task,
        framework=body.framework,
        license=body.license,
        status=body.status,
        metadata_=body.metadata,
        organization_id=org_id,
        project_id=body.project_id,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
        approval_status=approval,
    )
    db.add(asset)
    await db.flush()
    db.add(
        ApplicationVersion(
            application_id=asset.id,
            version="1.0",
            content_kind="none",
        )
    )
    await db.flush()
    return asset


async def _create_app_version(
    db: AsyncSession, asset_id: str, body: ApplicationVersionCreate, user: User
) -> ApplicationVersion:
    v = ApplicationVersion(
        application_id=asset_id,
        version=body.version,
        changelog=body.changelog,
        metadata_=body.metadata,
        deployment_environment=body.deployment_environment,
    )
    apply_storage_placement(v, body)
    db.add(v)
    await db.flush()
    return v


APPLICATION_CONFIG = AssetTypeConfig(
    name="application",
    prefix="/applications",
    tags=["applications"],
    asset_model=ApplicationAsset,
    read_schema=ApplicationRead,
    create_schema=ApplicationCreate,
    patch_schema=ApplicationUpdate,
    version_model=ApplicationVersion,
    version_read_schema=ApplicationVersionRead,
    version_create_schema=ApplicationVersionCreate,
    version_patch_schema=ApplicationVersionPatch,
    parent_fk_attr="application_id",
    create_asset=_create_application,
    create_version=_create_app_version,
    content_routes=True,
)


# ---------------------------------------------------------------------------
# tools
# ---------------------------------------------------------------------------

async def _create_tool(db: AsyncSession, body: ToolCreate, user: User) -> ToolAsset:
    org_id = resolve_asset_organization_id(user)
    if await _name_taken(db, ToolAsset, body.name, org_id):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="A tool with this name already exists in the organisation",
            field="name",
        )
    await validate_asset_policy(
        db,
        organization_id=org_id,
        license_value=body.license,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
    )
    await ensure_catalog_quota_allows_create(db, org_id)
    await ensure_project_catalog_quota_allows_create(db, org_id, body.project_id)
    await ensure_project_assignable(db, user, body.project_id, org_id)
    approval = await resolve_initial_catalog_approval_status(db, org_id)
    asset = ToolAsset(
        name=body.name,
        description=body.description,
        owner=body.owner,
        type_=body.type,
        tags=body.tags or [],
        task=body.task,
        framework=body.framework,
        license=body.license,
        status=body.status,
        metadata_=body.metadata,
        organization_id=org_id,
        project_id=body.project_id,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
        approval_status=approval,
    )
    db.add(asset)
    await db.flush()
    return asset


async def _create_tool_version(
    db: AsyncSession, asset_id: str, body: ToolVersionCreate, user: User
) -> ToolVersion:
    v = ToolVersion(
        tool_id=asset_id,
        version=body.version,
        changelog=body.changelog,
        deployment_environment=body.deployment_environment,
        metadata_=body.metadata,
    )
    apply_storage_placement(v, body)
    db.add(v)
    await db.flush()
    return v


def _patch_tool(asset: ToolAsset, data: dict) -> None:
    if "type" in data:
        asset.type_ = data.pop("type")
    if "metadata" in data:
        asset.metadata_ = data.pop("metadata")
    for k, v in data.items():
        setattr(asset, k, v)


TOOL_CONFIG = AssetTypeConfig(
    name="tool",
    prefix="/tools",
    tags=["tools"],
    asset_model=ToolAsset,
    read_schema=ToolRead,
    create_schema=ToolCreate,
    patch_schema=ToolUpdate,
    version_model=ToolVersion,
    version_read_schema=ToolVersionRead,
    version_create_schema=ToolVersionCreate,
    version_patch_schema=ToolVersionPatch,
    parent_fk_attr="tool_id",
    create_asset=_create_tool,
    create_version=_create_tool_version,
    apply_patch=_patch_tool,
    content_routes=True,
)


# ---------------------------------------------------------------------------
# artifacts
# ---------------------------------------------------------------------------

async def _create_artifact(db: AsyncSession, body: ArtifactCreate, user: User) -> ArtifactAsset:
    org_id = resolve_asset_organization_id(user)
    if await _name_taken(db, ArtifactAsset, body.name, org_id):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="An artifact with this name already exists in the organisation",
            field="name",
        )
    await validate_asset_policy(
        db,
        organization_id=org_id,
        license_value=None,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
    )
    await ensure_catalog_quota_allows_create(db, org_id)
    await ensure_project_catalog_quota_allows_create(db, org_id, body.project_id)
    await ensure_project_assignable(db, user, body.project_id, org_id)
    approval = await resolve_initial_catalog_approval_status(db, org_id)
    asset = ArtifactAsset(
        name=body.name,
        description=body.description,
        owner=body.owner,
        type_=body.type,
        tags=body.tags or [],
        organization_id=org_id,
        project_id=body.project_id,
        data_sensitivity=body.data_sensitivity,
        export_controlled=body.export_controlled,
        approval_status=approval,
    )
    db.add(asset)
    await db.flush()
    return asset


async def _create_artifact_version(
    db: AsyncSession, asset_id: str, body: ArtifactVersionCreate, user: User
) -> ArtifactVersion:
    v = ArtifactVersion(
        artifact_id=asset_id,
        version=body.version,
        changelog=body.changelog,
        metadata_=body.metadata,
    )
    apply_storage_placement(v, body)
    db.add(v)
    await db.flush()
    return v


def _patch_artifact(asset: ArtifactAsset, data: dict) -> None:
    if "type" in data:
        asset.type_ = data.pop("type")
    if "metadata" in data:
        asset.metadata_ = data.pop("metadata")
    for k, v in data.items():
        setattr(asset, k, v)


def _sync_artifact_current_pointer(ver: ArtifactVersion, _user: User) -> None:
    """Keep denormalised asset storage_* columns aligned with the latest upload."""
    from sqlalchemy.orm import object_session

    session = object_session(ver)
    if session is None:
        return
    asset = session.get(ArtifactAsset, ver.artifact_id)
    if asset is None:
        return
    if ver.content_kind == "uploaded" and ver.storage_path:
        asset.storage_path = ver.storage_path
        asset.file_size = ver.file_size
        asset.content_type = ver.content_type


ARTIFACT_CONFIG = AssetTypeConfig(
    name="artifact",
    prefix="/artifacts",
    tags=["artifacts"],
    asset_model=ArtifactAsset,
    read_schema=ArtifactRead,
    create_schema=ArtifactCreate,
    patch_schema=ArtifactPatch,
    version_model=ArtifactVersion,
    version_read_schema=ArtifactVersionRead,
    version_create_schema=ArtifactVersionCreate,
    version_patch_schema=ArtifactVersionPatch,
    parent_fk_attr="artifact_id",
    create_asset=_create_artifact,
    create_version=_create_artifact_version,
    apply_patch=_patch_artifact,
    content_routes=True,
    after_content_change=_sync_artifact_current_pointer,
)


# ---------------------------------------------------------------------------
# modules
# ---------------------------------------------------------------------------

async def _create_module(db: AsyncSession, body: ModuleCreate, user: User) -> ModuleAsset:
    org_id = resolve_asset_organization_id(user)
    if await _name_taken(db, ModuleAsset, body.name, org_id):
        raise_problem(
            status_code=400,
            code="asset.name_taken",
            detail="A module with this name already exists in the organisation",
            field="name",
        )
    await ensure_catalog_quota_allows_create(db, org_id)
    await ensure_project_catalog_quota_allows_create(db, org_id, body.project_id)
    await ensure_project_assignable(db, user, body.project_id, org_id)
    asset = ModuleAsset(
        name=body.name,
        description=body.description,
        owner=body.owner,
        tags=body.tags or [],
        org_scope=body.org_scope,
        project_scope=body.project_scope,
        visibility=body.visibility,
        created_by_user_id=user.id,
        organization_id=org_id,
        project_id=body.project_id,
    )
    db.add(asset)
    await db.flush()
    return asset


async def _create_module_version(
    db: AsyncSession, asset_id: str, body: ModuleVersionCreate, user: User
) -> ModuleVersion:
    v = ModuleVersion(
        module_id=asset_id,
        version=body.version,
        changelog=body.changelog,
        metadata_=body.metadata,
        compatibility=body.compatibility,
        dependencies=body.dependencies,
        sbom_json=body.sbom_json,
        signature_b64=body.signature_b64,
        signing_key_id=body.signing_key_id,
        publish_status="pending_approval",
        requested_by_user_id=user.id,
    )
    apply_storage_placement(v, body)
    db.add(v)
    await db.flush()
    return v


def _guard_module_lifecycle_transition(
    version: ModuleVersion, target: str
) -> None:
    if target == "published" and version.publish_status != "approved":
        raise_problem(
            status_code=409,
            code="module.approval_required",
            detail="Module version must be approved before it can be published",
        )


def _mark_module_content_pending(
    version: ModuleVersion, user: User
) -> None:
    """Any package change invalidates the previous approval."""
    version.publish_status = "pending_approval"
    version.lifecycle_status = "draft"
    version.lifecycle_changed_at = datetime.now(timezone.utc)
    version.lifecycle_changed_by = user.id
    version.requested_by_user_id = user.id
    version.approved_by_user_id = None
    version.approved_at = None
    version.rejection_reason = None


def _require_approved_module_download(
    version: ModuleVersion, _user: User
) -> None:
    if version.publish_status != "approved":
        raise_problem(
            status_code=403,
            code="module.not_approved",
            detail="Only approved module versions are downloadable",
        )


MODULE_CONFIG = AssetTypeConfig(
    name="module",
    prefix="/modules",
    tags=["modules"],
    asset_model=ModuleAsset,
    read_schema=ModuleRead,
    create_schema=ModuleCreate,
    patch_schema=ModulePatch,
    version_model=ModuleVersion,
    version_read_schema=ModuleVersionRead,
    version_create_schema=None,
    version_patch_schema=ModuleVersionPatch,
    parent_fk_attr="module_id",
    create_asset=_create_module,
    create_version=None,
    use_catalog_access_predicate=False,
    content_routes=True,
    extra_version_routes=True,
    # Bespoke collection routes retain approval filtering and notifications.
    version_collection_routes=False,
    before_lifecycle_transition=_guard_module_lifecycle_transition,
    after_content_change=_mark_module_content_pending,
    authorize_content_download=_require_approved_module_download,
)
