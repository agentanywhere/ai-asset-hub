"""Uniform asset router factory (Phase 3.1).

``build_asset_router(cfg)`` emits the standard CRUD / archive / versions / content
route set for one asset type. Type-specific routes (prompt preview, module
approval, …) are attached by the caller on the returned router.

Note: do not enable ``from __future__ import annotations`` here. FastAPI needs
real class objects in endpoint annotations (CreateSchema, PatchSchema, …).
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.errors import raise_problem
from app.core.audit import record_audit_event
from app.core.catalog_access import catalog_access_predicate
from app.core.content_block import validate_lifecycle_transition
from app.core.content_service import (
    ContentConflictError,
    assert_purge_allowed,
    attach_artifact_ref,
    attach_endpoint,
    attach_external_uri,
    attach_inline,
    attach_uploaded,
    commit_presigned_upload,
    detach,
    open_uploaded_content_stream,
    presign_download,
    presign_upload,
    purge_version_objects,
    verify,
)
from app.core.custody import (
    CustodyError,
    CustodyModeError,
    CustodyQuotaExceeded,
    plan_uri_ingest,
)
from app.core.database import get_db
from app.core.storage.placement import (
    PLACEMENT_FIELDS,
    apply_storage_placement,
    placement_values,
    require_placement_allowed,
)
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.security import get_current_user, require_roles
from app.core.tenancy import (
    catalog_asset_scope,
    require_org_for_write,
)
from app.models import Role, User
from app.models.organization import Organization
from app.schemas.common import Page
from app.workers.retrieval import (
    RetrievalChecksumError,
    RetrievalError,
    run_retrieval_for_version,
)

log = logging.getLogger(__name__)


CreateHook = Callable[..., Awaitable[Any]]
VersionCreateHook = Callable[..., Awaitable[Any]]
PatchDataHook = Callable[[dict[str, Any], User], Awaitable[None]]
PrePatchHook = Callable[[AsyncSession, Any, dict[str, Any], User], Awaitable[None]]
VersionLifecycleGuard = Callable[[Any, str], None]
VersionContentHook = Callable[[Any, User], None]
VersionDownloadGuard = Callable[[Any, User], None]

_CONTENT_PATCH_FIELDS = {
    "content_kind",
    "storage_path",
    "external_uri",
    "artifact_id",
    "inline_content",
    "endpoint_url",
    "checksum_sha256",
    "checksum_verified_at",
    "file_size",
    "content_type",
    "media_type",
}


@dataclass
class AssetTypeConfig:
    """Configuration for one catalogue asset type."""

    name: str  # model, dataset, …
    prefix: str  # /models
    tags: list[str]
    asset_model: type
    read_schema: type
    create_schema: type
    patch_schema: type | None = None
    version_model: type | None = None
    version_read_schema: type | None = None
    version_create_schema: type | None = None
    version_patch_schema: type | None = None
    version_content_fields: set[str] = field(default_factory=set)
    version_collection_routes: bool = True
    before_lifecycle_transition: VersionLifecycleGuard | None = None
    after_content_change: VersionContentHook | None = None
    authorize_content_download: VersionDownloadGuard | None = None
    versions_relationship: str = "versions"
    parent_fk_attr: str = ""  # e.g. model_id on ModelVersion
    public_column: Any = None
    # Required at router build time; None is refused in build_asset_router (no HTTP 501).
    create_asset: CreateHook | None = None
    create_version: VersionCreateHook | None = None
    filter_patch_data: PatchDataHook | None = None
    before_patch: PrePatchHook | None = None
    apply_patch: Callable[[Any, dict], None] | None = None
    extra_version_routes: bool = True
    content_routes: bool = True
    # Set False for module hub (uses catalog_asset_scope only; no approval_status column).
    use_catalog_access_predicate: bool = True


def _envelope_response(
    items: list[Any],
    *,
    total: int,
    skip: int,
    limit: int,
    envelope: bool,
    request: Request,
) -> Any:
    if not envelope:
        log.warning(
            "Deprecated ?envelope=false used on %s %s — remove before the next minor release",
            request.method,
            request.url.path,
        )
        return items
    return Page(items=items, total=total, skip=skip, limit=limit)


def build_asset_router(cfg: AssetTypeConfig) -> APIRouter:
    if cfg.create_asset is None:
        raise ValueError(
            f"AssetTypeConfig.create_asset is required for {cfg.name!r} "
            "(dead HTTP 501 path removed; configure the create hook)"
        )
    router = APIRouter(prefix=cfg.prefix, tags=cfg.tags, route_class=CommitBeforeResponseRoute)
    Asset = cfg.asset_model
    Read = cfg.read_schema
    # Capture schema classes as locals so FastAPI/Pydantic see real types
    # (annotating ``body: cfg.create_schema`` leaves an unresolved ForwardRef).
    CreateSchema = cfg.create_schema
    PatchSchema = cfg.patch_schema
    VersionCreateSchema = cfg.version_create_schema
    VersionPatchSchema = cfg.version_patch_schema

    def _access(user: User, *, include_archived: bool = False):
        if not cfg.use_catalog_access_predicate:
            # Modules and similar types without catalog approval use raw scope only.
            scope = catalog_asset_scope(Asset.organization_id, Asset.project_id, user)
            archived_col = getattr(Asset, "archived_at", None)
            if archived_col is not None and not include_archived:
                return and_(scope, archived_col.is_(None))
            return scope
        kwargs: dict[str, Any] = {
            "include_archived": include_archived,
        }
        archived_col = getattr(Asset, "archived_at", None)
        if archived_col is not None:
            kwargs["archived_at_column"] = archived_col
        if cfg.public_column is not None:
            kwargs["public_column"] = cfg.public_column
        # Always pass the real approval_status column; never pass None.
        return catalog_access_predicate(
            Asset.organization_id,
            Asset.project_id,
            Asset.id,
            Asset.approval_status,
            cfg.name,
            user,
            **kwargs,
        )

    def _write_access(user: User, *, include_archived: bool = False):
        """Tenant write scope only — never public_column or cross-tenant read grants.

        Read visibility (``_access``) may expose another organisation's public
        catalogue row. Mutations must not inherit that widening, or a foreign
        editor could PATCH/archive a shared public model.
        """
        scope = catalog_asset_scope(Asset.organization_id, Asset.project_id, user)
        archived_col = getattr(Asset, "archived_at", None)
        if archived_col is not None and not include_archived:
            return and_(scope, archived_col.is_(None))
        return scope

    async def _get_asset(
        db: AsyncSession,
        asset_id: str,
        user: User,
        *,
        include_archived: bool = False,
        for_write: bool = False,
    ):
        opts = []
        if cfg.version_model is not None and hasattr(Asset, cfg.versions_relationship):
            opts.append(selectinload(getattr(Asset, cfg.versions_relationship)))
        predicate = (
            _write_access(user, include_archived=include_archived)
            if for_write
            else _access(user, include_archived=include_archived)
        )
        q = select(Asset).options(*opts).where(and_(Asset.id == asset_id, predicate))
        row = (await db.execute(q)).scalar_one_or_none()
        if not row:
            raise_problem(status_code=404, code="asset.not_found", detail=f"{cfg.name} not found")
        return row

    @router.get("")
    async def list_assets(
        request: Request,
        skip: int = Query(0, ge=0),
        limit: int = Query(50, ge=1, le=200),
        q: str | None = None,
        tag: str | None = None,
        owner: str | None = None,
        status: str | None = None,
        archived: bool | None = None,
        data_sensitivity: str | None = None,
        export_controlled: bool | None = None,
        project_id: str | None = None,
        sort: str = Query("created_at"),
        order: str = Query("desc"),
        envelope: bool = Query(True),
        db: AsyncSession = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        include_archived = bool(archived) if archived is not None else False
        if archived is False:
            include_archived = False
        filters = [_access(user, include_archived=include_archived)]
        if archived is True and hasattr(Asset, "archived_at"):
            filters.append(Asset.archived_at.is_not(None))
        elif archived is False and hasattr(Asset, "archived_at"):
            filters.append(Asset.archived_at.is_(None))
        if q:
            like = f"%{q}%"
            name_col = Asset.name
            desc_col = getattr(Asset, "description", None)
            if desc_col is not None:
                filters.append(or_(name_col.ilike(like), desc_col.ilike(like)))
            else:
                filters.append(name_col.ilike(like))
        if tag is not None and hasattr(Asset, "tags"):
            # JSONB contains
            filters.append(Asset.tags.contains([tag]))
        if owner is not None and hasattr(Asset, "owner"):
            filters.append(Asset.owner == owner)
        if status is not None and hasattr(Asset, "status"):
            filters.append(Asset.status == status)
        if data_sensitivity is not None and hasattr(Asset, "data_sensitivity"):
            filters.append(Asset.data_sensitivity == data_sensitivity)
        if export_controlled is not None and hasattr(Asset, "export_controlled"):
            filters.append(Asset.export_controlled.is_(export_controlled))
        if project_id is not None and hasattr(Asset, "project_id"):
            filters.append(Asset.project_id == project_id)

        allowed_sort = {"created_at", "name", "updated_at"}
        if sort not in allowed_sort:
            raise_problem(
                status_code=400,
                code="list.invalid_sort",
                detail=f"Unsupported sort field {sort!r}; allowed: {sorted(allowed_sort)}",
                field="sort",
            )
        if order not in {"asc", "desc"}:
            raise_problem(
                status_code=400,
                code="list.invalid_order",
                detail="order must be asc or desc",
                field="order",
            )
        sort_col = getattr(Asset, sort, Asset.created_at)
        order_by = sort_col.asc() if order == "asc" else sort_col.desc()

        total = (await db.execute(select(func.count()).select_from(Asset).where(and_(*filters)))).scalar_one()
        opts = []
        if cfg.version_model is not None and hasattr(Asset, cfg.versions_relationship):
            opts.append(selectinload(getattr(Asset, cfg.versions_relationship)))
        rows = (
            (
                await db.execute(
                    select(Asset).options(*opts).where(and_(*filters)).order_by(order_by).offset(skip).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        items = [Read.model_validate(r) for r in rows]
        return _envelope_response(items, total=int(total), skip=skip, limit=limit, envelope=envelope, request=request)

    @router.post("", status_code=201, response_model=Read)
    async def create_asset(
        body: CreateSchema,
        db: AsyncSession = Depends(get_db),
        user: User = require_roles(Role.EDITOR, Role.ADMIN),
    ):
        require_org_for_write(user)
        asset = await cfg.create_asset(db, body, user)
        await record_audit_event(
            db,
            action=f"{cfg.name}.create",
            resource_type=cfg.name,
            resource_id=str(asset.id),
            actor_user_id=user.id,
            details={"name": getattr(asset, "name", None)},
        )
        # reload with versions
        return Read.model_validate(await _get_asset(db, asset.id, user, include_archived=True))

    @router.get("/{asset_id}", response_model=Read)
    async def get_asset(
        asset_id: str,
        db: AsyncSession = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        return Read.model_validate(await _get_asset(db, asset_id, user))

    if PatchSchema is not None:

        @router.patch("/{asset_id}", response_model=Read)
        async def patch_asset(
            asset_id: str,
            body: PatchSchema,
            db: AsyncSession = Depends(get_db),
            user: User = require_roles(Role.EDITOR, Role.ADMIN),
        ):
            asset = await _get_asset(db, asset_id, user, for_write=True)
            data = body.model_dump(exclude_unset=True)
            if cfg.filter_patch_data:
                await cfg.filter_patch_data(data, user)
            if cfg.before_patch:
                await cfg.before_patch(db, asset, data, user)
            if cfg.apply_patch:
                cfg.apply_patch(asset, data)
            else:
                for k, v in data.items():
                    if k == "metadata":
                        setattr(asset, "metadata_", v)
                    elif k == "type":
                        setattr(asset, "type_", v)
                    else:
                        setattr(asset, k, v)
            await db.flush()
            await record_audit_event(
                db,
                action=f"{cfg.name}.update",
                resource_type=cfg.name,
                resource_id=asset_id,
                actor_user_id=user.id,
                details={"fields": sorted(data.keys())},
            )
            return Read.model_validate(await _get_asset(db, asset_id, user, for_write=True))

    @router.delete("/{asset_id}", status_code=204)
    async def archive_asset(
        asset_id: str,
        reason: str | None = None,
        db: AsyncSession = Depends(get_db),
        user: User = require_roles(Role.EDITOR, Role.ADMIN),
    ):
        # include_archived=True so a second DELETE sees the existing asset and returns 409
        # instead of 404 (which would be misleading for callers checking idempotency).
        asset = await _get_asset(db, asset_id, user, include_archived=True, for_write=True)
        if getattr(asset, "archived_at", None) is not None:
            raise_problem(
                status_code=409,
                code="asset.already_archived",
                detail="Asset is already archived",
            )
        asset.archived_at = datetime.now(timezone.utc)
        if hasattr(asset, "archived_by_user_id"):
            asset.archived_by_user_id = user.id
        if hasattr(asset, "archive_reason"):
            asset.archive_reason = reason
        await db.flush()
        await record_audit_event(
            db,
            action=f"{cfg.name}.archive",
            resource_type=cfg.name,
            resource_id=asset_id,
            actor_user_id=user.id,
            details={"reason": reason},
        )
        return None

    @router.post("/{asset_id}/restore", response_model=Read)
    async def restore_asset(
        asset_id: str,
        db: AsyncSession = Depends(get_db),
        user: User = require_roles(Role.EDITOR, Role.ADMIN),
    ):
        asset = await _get_asset(db, asset_id, user, include_archived=True, for_write=True)
        if getattr(asset, "archived_at", None) is None:
            raise_problem(
                status_code=409,
                code="asset.not_archived",
                detail="Asset is not archived",
            )
        asset.archived_at = None
        if hasattr(asset, "archived_by_user_id"):
            asset.archived_by_user_id = None
        if hasattr(asset, "archive_reason"):
            asset.archive_reason = None
        await db.flush()
        await record_audit_event(
            db,
            action=f"{cfg.name}.restore",
            resource_type=cfg.name,
            resource_id=asset_id,
            actor_user_id=user.id,
        )
        return Read.model_validate(await _get_asset(db, asset_id, user, for_write=True))

    @router.delete("/{asset_id}/purge", status_code=204)
    async def purge_asset(
        asset_id: str,
        db: AsyncSession = Depends(get_db),
        user: User = require_roles(Role.ADMIN),
    ):
        asset = await _get_asset(db, asset_id, user, include_archived=True, for_write=True)
        try:
            await assert_purge_allowed(
                db,
                organization_id=getattr(asset, "organization_id", None),
                resource_type=cfg.name,
                resource_id=asset_id,
            )
        except HTTPException as exc:
            # Persist the refusal before re-raising: get_db rolls back on HTTPException.
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            if exc.status_code == 409 and detail.get("code") == "governance.legal_hold":
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.purge_refused",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={"code": "governance.legal_hold"},
                )
                await db.commit()
            raise
        if cfg.version_model is not None:
            vers = (
                (
                    await db.execute(
                        select(cfg.version_model).where(getattr(cfg.version_model, cfg.parent_fk_attr) == asset_id)
                    )
                )
                .scalars()
                .all()
            )
            for v in vers:
                await purge_version_objects(v)
        await db.delete(asset)
        await db.flush()
        await record_audit_event(
            db,
            action=f"{cfg.name}.purge",
            resource_type=cfg.name,
            resource_id=asset_id,
            actor_user_id=user.id,
        )
        return None

    # ---- version metadata patch ----
    # This sits outside extra_version_routes so modules inherit the uniform PATCH
    # while retaining their custom approval/list/create surface.
    if cfg.version_model is not None and cfg.version_read_schema is not None and VersionPatchSchema is not None:
        PatchVModel = cfg.version_model
        PatchVRead = cfg.version_read_schema
        patch_fk = cfg.parent_fk_attr

        @router.patch(
            "/{asset_id}/versions/{version_id}",
            response_model=PatchVRead,
        )
        async def patch_version(
            asset_id: str,
            version_id: str,
            body: VersionPatchSchema,
            db: AsyncSession = Depends(get_db),
            user: User = require_roles(Role.EDITOR, Role.ADMIN),
        ):
            await _get_asset(db, asset_id, user, for_write=True)
            ver = (
                await db.execute(
                    select(PatchVModel).where(
                        PatchVModel.id == version_id,
                        getattr(PatchVModel, patch_fk) == asset_id,
                    )
                )
            ).scalar_one_or_none()
            if not ver:
                raise_problem(
                    status_code=404,
                    code="version.not_found",
                    detail="Version not found",
                )

            data = body.model_dump(exclude_unset=True)
            if "version" in data:
                raise_problem(
                    status_code=409,
                    code="version.string_immutable",
                    detail="The version string cannot be changed after creation",
                    field="version",
                )

            current = getattr(ver, "lifecycle_status", "draft") or "draft"
            if current != "draft":
                offending = sorted(set(data) - {"changelog", "metadata"})
                if offending:
                    field_name = offending[0]
                    raise_problem(
                        status_code=409,
                        code="version.immutable_after_publish",
                        detail=(f"Field {field_name!r} cannot be changed after the version is published"),
                        field=field_name,
                    )

            content_fields = sorted(set(data) & (_CONTENT_PATCH_FIELDS | cfg.version_content_fields))
            if content_fields:
                field_name = content_fields[0]
                raise_problem(
                    status_code=409,
                    code="version.content_fields_use_content_routes",
                    detail=(f"Field {field_name!r} is managed through the content routes"),
                    field=field_name,
                )

            placement_data = {key: data[key] for key in PLACEMENT_FIELDS if key in data}
            if placement_data:
                requested_placement = placement_values(ver)
                requested_placement.update(placement_data)
                require_placement_allowed(requested_placement)
                changed_placement = any(
                    requested_placement[field] != placement_values(ver)[field]
                    for field in placement_data
                )
                if changed_placement and getattr(ver, "storage_path", None):
                    raise_problem(
                        status_code=409,
                        code="version.storage_placement_immutable_after_upload",
                        detail="Storage placement cannot change after an object key is assigned",
                        field=sorted(placement_data)[0],
                    )

            orm_names = {
                "metadata": "metadata_",
                "type": "type_",
                "format": "format_",
            }
            unsupported = sorted(key for key in data if not hasattr(PatchVModel, orm_names.get(key, key)))
            if unsupported:
                field_name = unsupported[0]
                raise_problem(
                    status_code=409,
                    code="version.field_not_supported",
                    detail=(f"Field {field_name!r} is not supported for {cfg.name} versions"),
                    field=field_name,
                )

            for key, value in data.items():
                if key == "metadata":
                    setattr(ver, "metadata_", value)
                elif key == "type":
                    setattr(ver, "type_", value)
                elif key == "format":
                    setattr(ver, "format_", value)
                else:
                    setattr(ver, key, value)
            await db.flush()
            await record_audit_event(
                db,
                action=f"{cfg.name}.version.update",
                resource_type=cfg.name,
                resource_id=asset_id,
                actor_user_id=user.id,
                details={"version_id": version_id, "fields": sorted(data)},
            )
            return PatchVRead.model_validate(ver)

    # ---- remaining standard version routes ----
    if cfg.extra_version_routes and cfg.version_model is not None and cfg.version_read_schema is not None:
        VModel = cfg.version_model
        VRead = cfg.version_read_schema
        fk = cfg.parent_fk_attr

        if cfg.version_collection_routes:

            @router.get("/{asset_id}/versions")
            async def list_versions(
                request: Request,
                asset_id: str,
                skip: int = 0,
                limit: int = 50,
                envelope: bool = Query(True),
                db: AsyncSession = Depends(get_db),
                user: User = Depends(get_current_user),
            ):
                await _get_asset(db, asset_id, user)
                total = (
                    await db.execute(select(func.count()).select_from(VModel).where(getattr(VModel, fk) == asset_id))
                ).scalar_one()
                rows = (
                    (
                        await db.execute(
                            select(VModel)
                            .where(getattr(VModel, fk) == asset_id)
                            .order_by(VModel.created_at.desc())
                            .offset(skip)
                            .limit(limit)
                        )
                    )
                    .scalars()
                    .all()
                )
                items = [VRead.model_validate(r) for r in rows]
                return _envelope_response(
                    items,
                    total=int(total),
                    skip=skip,
                    limit=limit,
                    envelope=envelope,
                    request=request,
                )

            if VersionCreateSchema is not None and cfg.create_version is not None:

                @router.post(
                    "/{asset_id}/versions",
                    status_code=201,
                    response_model=VRead,
                )
                async def create_version(
                    asset_id: str,
                    body: VersionCreateSchema,
                    db: AsyncSession = Depends(get_db),
                    user: User = require_roles(Role.EDITOR, Role.ADMIN),
                ):
                    await _get_asset(db, asset_id, user, for_write=True)
                    existing = (
                        await db.execute(
                            select(VModel).where(
                                getattr(VModel, fk) == asset_id,
                                VModel.version == body.version,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing:
                        raise_problem(
                            status_code=400,
                            code="version.duplicate",
                            detail="Version already exists",
                            field="version",
                        )
                    placement_data = {
                        key: value
                        for key, value in body.model_dump(exclude_unset=True).items()
                        if key in PLACEMENT_FIELDS
                    }
                    require_placement_allowed(placement_data)
                    ver = await cfg.create_version(db, asset_id, body, user)
                    apply_storage_placement(ver, placement_data)
                    await record_audit_event(
                        db,
                        action=f"{cfg.name}.version.create",
                        resource_type=cfg.name,
                        resource_id=asset_id,
                        actor_user_id=user.id,
                        details={
                            "version_id": str(ver.id),
                            "version": ver.version,
                        },
                    )
                    return VRead.model_validate(ver)

        @router.get("/{asset_id}/versions/{version_id}", response_model=VRead)
        async def get_version(
            asset_id: str,
            version_id: str,
            db: AsyncSession = Depends(get_db),
            user: User = Depends(get_current_user),
        ):
            await _get_asset(db, asset_id, user)
            ver = (
                await db.execute(select(VModel).where(VModel.id == version_id, getattr(VModel, fk) == asset_id))
            ).scalar_one_or_none()
            if not ver:
                raise_problem(status_code=404, code="version.not_found", detail="Version not found")
            return VRead.model_validate(ver)

        @router.delete("/{asset_id}/versions/{version_id}", status_code=204)
        async def delete_version(
            asset_id: str,
            version_id: str,
            db: AsyncSession = Depends(get_db),
            user: User = require_roles(Role.EDITOR, Role.ADMIN),
        ):
            await _get_asset(db, asset_id, user, for_write=True)
            ver = (
                await db.execute(select(VModel).where(VModel.id == version_id, getattr(VModel, fk) == asset_id))
            ).scalar_one_or_none()
            if not ver:
                raise_problem(status_code=404, code="version.not_found", detail="Version not found")
            status = getattr(ver, "lifecycle_status", "draft") or "draft"
            if status != "draft":
                raise_problem(
                    status_code=409,
                    code="version.not_draft",
                    detail="Only draft versions may be deleted",
                )
            await purge_version_objects(ver)
            await db.delete(ver)
            await db.flush()
            await record_audit_event(
                db,
                action=f"{cfg.name}.version.delete",
                resource_type=cfg.name,
                resource_id=asset_id,
                actor_user_id=user.id,
                details={"version_id": version_id},
            )
            return None

        @router.post("/{asset_id}/versions/{version_id}/lifecycle", response_model=VRead)
        async def transition_lifecycle(
            asset_id: str,
            version_id: str,
            body: dict,
            db: AsyncSession = Depends(get_db),
            user: User = require_roles(Role.EDITOR, Role.ADMIN),
        ):
            await _get_asset(db, asset_id, user, for_write=True)
            ver = (
                await db.execute(select(VModel).where(VModel.id == version_id, getattr(VModel, fk) == asset_id))
            ).scalar_one_or_none()
            if not ver:
                raise_problem(status_code=404, code="version.not_found", detail="Version not found")
            target = (body or {}).get("status") or (body or {}).get("lifecycle_status")
            if not target:
                raise_problem(
                    status_code=422,
                    code="lifecycle.missing_status",
                    detail="status is required",
                    field="status",
                )
            current = getattr(ver, "lifecycle_status", "draft") or "draft"
            try:
                validate_lifecycle_transition(current, target)
            except ValueError as e:
                raise_problem(
                    status_code=409,
                    code="lifecycle.forbidden",
                    detail=str(e),
                )
            if cfg.before_lifecycle_transition is not None:
                cfg.before_lifecycle_transition(ver, target)
            ver.lifecycle_status = target
            ver.lifecycle_changed_at = datetime.now(timezone.utc)
            ver.lifecycle_changed_by = user.id
            await db.flush()
            await record_audit_event(
                db,
                action=f"{cfg.name}.version.lifecycle",
                resource_type=cfg.name,
                resource_id=asset_id,
                actor_user_id=user.id,
                details={"version_id": version_id, "from": current, "to": target},
            )
            return VRead.model_validate(ver)

        if cfg.content_routes:

            async def _load_version(db, asset_id, version_id, user, *, for_write: bool = False):
                asset = await _get_asset(db, asset_id, user, for_write=for_write)
                ver = (
                    await db.execute(select(VModel).where(VModel.id == version_id, getattr(VModel, fk) == asset_id))
                ).scalar_one_or_none()
                if not ver:
                    raise_problem(status_code=404, code="version.not_found", detail="Version not found")
                return asset, ver

            @router.post(
                "/{asset_id}/versions/{version_id}/content/external-uri",
                response_model=VRead,
            )
            async def content_external_uri(
                asset_id: str,
                version_id: str,
                body: dict,
                replace: bool = False,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                uri = (body or {}).get("uri") or (body or {}).get("external_uri")
                if not uri:
                    raise_problem(
                        status_code=422,
                        code="content.missing_external_uri",
                        detail="uri is required",
                        field="uri",
                    )
                checksum = (body or {}).get("checksum_sha256")
                declared_size = (body or {}).get("size_bytes") or (body or {}).get("content_length")
                if declared_size is not None:
                    try:
                        declared_size = int(declared_size)
                    except (TypeError, ValueError):
                        raise_problem(
                            status_code=422,
                            code="content.invalid_size_bytes",
                            detail="size_bytes must be an integer",
                            field="size_bytes",
                        )

                org_id = getattr(asset, "organization_id", None) or getattr(user, "organization_id", None)
                org = await db.get(Organization, org_id) if org_id else None
                kms_ref = getattr(org, "kms_key_reference", None) if org else None

                try:
                    plan = await plan_uri_ingest(
                        db,
                        organization_id=org_id,
                        org=org,
                        asset=asset,
                        version=ver,
                        uri=str(uri),
                        asset_type=cfg.name,
                        request_mode=(body or {}).get("custody_mode"),
                        declared_size=declared_size,
                        checksum=checksum,
                    )
                except CustodyQuotaExceeded as e:
                    raise_problem(
                        status_code=403,
                        code="custody.quota_exceeded",
                        detail=str(e),
                    )
                except CustodyModeError as e:
                    raise_problem(
                        status_code=422,
                        code="custody.invalid_mode",
                        detail=str(e),
                        field="custody_mode",
                    )
                except CustodyError as e:
                    msg = str(e)
                    if "URL guard" in msg or "blocked" in msg.lower():
                        raise_problem(
                            status_code=400,
                            code="content.invalid_external_uri",
                            detail=msg,
                            field="uri",
                        )
                    raise_problem(
                        status_code=400,
                        code="custody.ingest_rejected",
                        detail=msg,
                    )

                if plan.run_retrieval:
                    # Custody: retrieve bytes before returning. Quota already checked.
                    has_content = (getattr(ver, "content_kind", None) or "none") != "none"
                    if has_content and not replace:
                        raise_problem(
                            status_code=409,
                            code="content.conflict",
                            detail="Version already has content; pass replace=True to overwrite",
                        )
                    try:
                        await run_retrieval_for_version(
                            db,
                            ver,
                            asset_type=cfg.name,
                            organization_id=org_id,
                            kms_key_reference=kms_ref,
                            source_uri=plan.source_uri,
                        )
                    except RetrievalChecksumError as e:
                        raise_problem(
                            status_code=422,
                            code="custody.checksum_mismatch",
                            detail=str(e),
                        )
                    except RetrievalError as e:
                        raise_problem(
                            status_code=502,
                            code="custody.retrieval_failed",
                            detail=str(e),
                        )
                    except ContentConflictError as e:
                        raise_problem(
                            status_code=409,
                            code="content.conflict",
                            detail=str(e),
                        )
                else:
                    try:
                        await attach_external_uri(
                            ver,
                            uri,
                            asset_type=cfg.name,
                            checksum=checksum,
                            replace=replace,
                        )
                    except ContentConflictError as e:
                        raise_problem(
                            status_code=409,
                            code="content.conflict",
                            detail=str(e),
                        )
                    except ValueError as e:
                        raise_problem(
                            status_code=400,
                            code="content.invalid_external_uri",
                            detail=str(e),
                            field="uri",
                        )

                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.external_uri",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={
                        "version_id": version_id,
                        "uri_scheme": str(uri).split(":", 1)[0].lower(),
                        "custody_effective": plan.decision.effective,
                        "custody_reason": plan.decision.reason,
                    },
                )
                return VRead.model_validate(ver)

            @router.post(
                "/{asset_id}/versions/{version_id}/content/endpoint",
                response_model=VRead,
            )
            async def content_endpoint(
                asset_id: str,
                version_id: str,
                body: dict,
                replace: bool = False,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                _asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                url = (body or {}).get("url") or (body or {}).get("endpoint_url")
                if not url:
                    raise_problem(
                        status_code=422,
                        code="content.missing_endpoint_url",
                        detail="url is required",
                        field="url",
                    )
                environment = (body or {}).get("environment") or (body or {}).get("deployment_environment")
                try:
                    await attach_endpoint(
                        ver,
                        url,
                        environment=environment,
                        replace=replace,
                    )
                except ContentConflictError as e:
                    raise_problem(
                        status_code=409,
                        code="content.conflict",
                        detail=str(e),
                    )
                except ValueError as e:
                    raise_problem(
                        status_code=400,
                        code="content.invalid_endpoint_url",
                        detail=str(e),
                        field="url",
                    )
                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.endpoint",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={"version_id": version_id},
                )
                return VRead.model_validate(ver)

            @router.post(
                "/{asset_id}/versions/{version_id}/content/artifact-ref",
                response_model=VRead,
            )
            async def content_artifact_ref(
                asset_id: str,
                version_id: str,
                body: dict,
                replace: bool = False,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                _asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                target = (body or {}).get("artifact_id")
                if not target:
                    raise_problem(
                        status_code=422,
                        code="content.missing_artifact_id",
                        detail="artifact_id is required",
                        field="artifact_id",
                    )
                try:
                    await attach_artifact_ref(db, ver, target, user=user, replace=replace)
                except ContentConflictError as e:
                    raise_problem(
                        status_code=409,
                        code="content.conflict",
                        detail=str(e),
                    )
                except LookupError as e:
                    raise_problem(
                        status_code=404,
                        code="content.artifact_not_found",
                        detail=str(e),
                        field="artifact_id",
                    )
                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.artifact_ref",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={"version_id": version_id, "artifact_id": target},
                )
                return VRead.model_validate(ver)

            @router.post(
                "/{asset_id}/versions/{version_id}/content/inline",
                response_model=VRead,
            )
            async def content_inline(
                asset_id: str,
                version_id: str,
                body: dict,
                replace: bool = False,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                _asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                text = (body or {}).get("text") or (body or {}).get("inline_content")
                if text is None or str(text).strip() == "":
                    raise_problem(
                        status_code=422,
                        code="content.missing_inline_content",
                        detail="text is required",
                        field="text",
                    )
                try:
                    await attach_inline(ver, str(text), replace=replace)
                except ContentConflictError as e:
                    raise_problem(
                        status_code=409,
                        code="content.conflict",
                        detail=str(e),
                    )
                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.inline",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={"version_id": version_id},
                )
                return VRead.model_validate(ver)

            @router.post(
                "/{asset_id}/versions/{version_id}/content/upload",
                response_model=VRead,
            )
            async def content_upload(
                asset_id: str,
                version_id: str,
                file: UploadFile = File(...),
                replace: bool = False,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                try:
                    await attach_uploaded(
                        db,
                        ver,
                        file,
                        org_id=getattr(asset, "organization_id", None),
                        asset_type=cfg.name,
                        asset_id=asset_id,
                        content_length=int(file.size) if file.size is not None else None,
                        replace=replace,
                    )
                except ContentConflictError as e:
                    raise_problem(status_code=409, code="content.conflict", detail=str(e))
                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.upload",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={"version_id": version_id},
                )
                return VRead.model_validate(ver)

            @router.post("/{asset_id}/versions/{version_id}/content/presign-upload")
            async def content_presign(
                asset_id: str,
                version_id: str,
                filename: str = "blob.bin",
                replace: bool = False,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                _asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                try:
                    result = await presign_upload(
                        ver,
                        filename,
                        asset_type=cfg.name,
                        asset_id=asset_id,
                        replace=replace,
                    )
                except ContentConflictError as e:
                    raise_problem(status_code=409, code="content.conflict", detail=str(e))
                # The presign handshake reserves uploaded-content storage before
                # bytes arrive. Keep the content-block discriminator consistent
                # with storage_path so the database single-source constraint holds.
                ver.content_kind = "uploaded"
                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.presign_upload",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={
                        "version_id": version_id,
                        "object_key": result.object_key,
                    },
                )
                return {
                    "upload_url": result.upload_url,
                    "object_key": result.object_key,
                    "expires_seconds": result.expires_seconds,
                }

            @router.post(
                "/{asset_id}/versions/{version_id}/content/commit",
                response_model=VRead,
            )
            async def content_commit(
                asset_id: str,
                version_id: str,
                body: dict,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                try:
                    await commit_presigned_upload(
                        db,
                        ver,
                        org_id=getattr(asset, "organization_id", None),
                        object_key=(body or {}).get("object_key"),
                        checksum_sha256=(body or {}).get("checksum_sha256"),
                        content_type=(body or {}).get("content_type"),
                        expected_size=(body or {}).get("expected_size"),
                    )
                except ValueError as e:
                    raise_problem(status_code=400, code="content.commit_failed", detail=str(e))
                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.commit",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={
                        "version_id": version_id,
                        "object_key": (body or {}).get("object_key"),
                    },
                )
                return VRead.model_validate(ver)

            @router.get("/{asset_id}/versions/{version_id}/content/download-url")
            async def content_download(
                asset_id: str,
                version_id: str,
                db: AsyncSession = Depends(get_db),
                user: User = Depends(get_current_user),
            ):
                _asset, ver = await _load_version(db, asset_id, version_id, user)
                if cfg.authorize_content_download is not None:
                    cfg.authorize_content_download(ver, user)
                try:
                    url = await presign_download(ver)
                except ValueError as e:
                    raise_problem(status_code=404, code="content.not_uploaded", detail=str(e))
                return {"url": url}

            @router.get("/{asset_id}/versions/{version_id}/content/download")
            async def content_download_stream(
                asset_id: str,
                version_id: str,
                db: AsyncSession = Depends(get_db),
                user: User = Depends(get_current_user),
                range: str | None = Header(default=None, alias="Range"),
            ):
                """Stream uploaded bytes through the Hub API (cross-host path).

                Same auth as ``download-url`` (JWT or ``X-API-Key``). Prefer a
                published object-store hostname and presigned ``download-url`` for
                large weights; this exists because a remote client cannot
                reach the store (``seaweedfs`` in Compose) across hosts when the SigV4 host is
                Docker-internal.
                Supports ``Range`` for resumable pulls. Does not buffer the
                object in memory.
                """
                _asset, ver = await _load_version(db, asset_id, version_id, user)
                if cfg.authorize_content_download is not None:
                    cfg.authorize_content_download(ver, user)
                try:
                    streamed = open_uploaded_content_stream(ver, range_header=range)
                except ValueError as e:
                    detail = str(e)
                    if (
                        "unsatisfiable" in detail
                        or "malformed" in detail
                        or "invalid" in detail
                        or "only bytes" in detail
                        or "multiple ranges" in detail
                    ):
                        raise_problem(
                            status_code=416,
                            code="content.range_unsatisfiable",
                            detail=detail,
                        )
                    raise_problem(status_code=404, code="content.not_uploaded", detail=detail)
                headers = {
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(streamed.content_length),
                }
                if streamed.checksum_sha256:
                    headers["X-Checksum-SHA256"] = streamed.checksum_sha256
                if streamed.filename:
                    headers["Content-Disposition"] = f'attachment; filename="{streamed.filename}"'
                status_code = 200
                if streamed.partial:
                    status_code = 206
                    headers["Content-Range"] = f"bytes {streamed.start}-{streamed.end}/{streamed.total_size}"
                return StreamingResponse(
                    streamed.chunks,
                    status_code=status_code,
                    media_type=streamed.content_type,
                    headers=headers,
                )

            @router.post("/{asset_id}/versions/{version_id}/content/verify")
            async def content_verify(
                asset_id: str,
                version_id: str,
                db: AsyncSession = Depends(get_db),
                user: User = Depends(get_current_user),
            ):
                from dataclasses import asdict

                _asset, ver = await _load_version(db, asset_id, version_id, user)
                result = await verify(
                    db,
                    ver,
                    actor_user_id=user.id,
                    asset_type=cfg.name,
                    asset_id=asset_id,
                    user=user,
                )
                await db.flush()
                return asdict(result)

            @router.delete("/{asset_id}/versions/{version_id}/content", status_code=204)
            async def content_detach(
                asset_id: str,
                version_id: str,
                db: AsyncSession = Depends(get_db),
                user: User = require_roles(Role.EDITOR, Role.ADMIN),
            ):
                _asset, ver = await _load_version(db, asset_id, version_id, user, for_write=True)
                await detach(ver, delete_object=True)
                if cfg.after_content_change is not None:
                    cfg.after_content_change(ver, user)
                await db.flush()
                await record_audit_event(
                    db,
                    action=f"{cfg.name}.content.detach",
                    resource_type=cfg.name,
                    resource_id=asset_id,
                    actor_user_id=user.id,
                    details={"version_id": version_id},
                )
                return None

    return router
