"""Governed private internal module hub (enterprise wedge).

list/get/create/archive/restore come from the factory router; the module-specific
approval, upload, verify-signature, and supply-chain routes are appended below.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi import BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api._asset_router import build_asset_router
from app.api.asset_configs import MODULE_CONFIG
from app.core.audit import record_audit_event
from app.core.content_service import attach_uploaded, presign_download
from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.core.storage.placement import apply_storage_placement
from app.core.tenancy import catalog_asset_scope, require_org_for_write
from app.core.webhook import notify_module_event
from app.models import User, Role
from app.models.module_hub import ModuleAsset, ModuleVersion, ModuleAuditEvent
from app.schemas.module_hub_schema import (
    ModuleAuditRead,
    ModuleDecision,
    ModuleSupplyChainPatch,
    ModuleVersionCreate,
    ModuleVersionRead,
    PendingModuleApprovalRead,
    ModuleVerifySignatureRequest,
    ModuleVerifySignatureResponse,
)

router = build_asset_router(MODULE_CONFIG)

MAX_MODULE_PACKAGE_BYTES = 200 * 1024 * 1024  # 200 MiB


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

async def _scoped_module(db: AsyncSession, module_id: str, user: User):
    """Load a module under tenant write scope (same predicate as factory for_write).

    Modules have no is_public widening, but mutating routes must never fall back to
    an unscoped ``select`` by id — that would let a foreign admin mutate another
    organisation's package when TENANT_ADMIN_BYPASS is off.
    """
    r = await db.execute(
        select(ModuleAsset).where(
            and_(
                ModuleAsset.id == module_id,
                catalog_asset_scope(ModuleAsset.organization_id, ModuleAsset.project_id, user),
            )
        )
    )
    return r.scalar_one_or_none()


async def _audit(
    db: AsyncSession,
    *,
    action: str,
    actor_user_id: str | None,
    module_id: str | None = None,
    module_version_id: str | None = None,
    details: dict | None = None,
) -> None:
    db.add(
        ModuleAuditEvent(
            module_id=module_id,
            module_version_id=module_version_id,
            actor_user_id=actor_user_id,
            action=action,
            details=details,
        )
    )
    await db.flush()


async def _audit_unified(
    db: AsyncSession,
    *,
    action: str,
    actor_user_id: str | None,
    resource_id: str | None,
    details: dict | None = None,
) -> None:
    await record_audit_event(
        db,
        action=action,
        resource_type="module",
        resource_id=resource_id,
        actor_user_id=actor_user_id,
        details=details,
    )


# ---------------------------------------------------------------------------
# module-scoped additional list filters (org_scope / project_scope)
# The factory list route already handles q, skip, limit, envelope.
# These extra params are appended by overriding the list endpoint path.
# ---------------------------------------------------------------------------

@router.get("/approvals/pending", response_model=list[PendingModuleApprovalRead], tags=["modules"])
async def list_pending_module_approvals(
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = require_roles(Role.ADMIN),
):
    stmt = (
        select(
            ModuleVersion.id,
            ModuleVersion.module_id,
            ModuleAsset.name,
            ModuleVersion.version,
            ModuleVersion.requested_by_user_id,
            ModuleVersion.created_at,
        )
        .join(ModuleAsset, ModuleAsset.id == ModuleVersion.module_id)
        .where(ModuleVersion.publish_status == "pending_approval")
        .order_by(ModuleVersion.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    out: list[PendingModuleApprovalRead] = []
    for vid, mid, module_name, version, requested_by_user_id, created_at in result.all():
        out.append(
            PendingModuleApprovalRead(
                id=vid,
                module_id=mid,
                module_name=module_name,
                version=version,
                requested_by_user_id=requested_by_user_id,
                created_at=created_at,
            )
        )
    return out


@router.get("/audit/events", response_model=list[ModuleAuditRead], tags=["modules"])
async def list_module_audit_events(
    module_id: str | None = Query(None),
    action: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = require_roles(Role.ADMIN),
):
    stmt = select(ModuleAuditEvent).order_by(ModuleAuditEvent.created_at.desc()).limit(limit)
    if module_id:
        stmt = stmt.where(ModuleAuditEvent.module_id == module_id)
    if action:
        stmt = stmt.where(ModuleAuditEvent.action == action)
    result = await db.execute(stmt)
    return [ModuleAuditRead.model_validate(e) for e in result.scalars().all()]


# ---------------------------------------------------------------------------
# version-level routes (approval, upload, download, supply-chain, signature)
# ---------------------------------------------------------------------------

@router.get("/{module_id}/versions", response_model=list[ModuleVersionRead], tags=["modules"])
async def list_module_versions(
    module_id: str,
    include_unapproved: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not await _scoped_module(db, module_id, current_user):
        raise HTTPException(status_code=404, detail="Module not found")
    stmt = select(ModuleVersion).where(ModuleVersion.module_id == module_id)
    if not include_unapproved or current_user.role != Role.ADMIN:
        stmt = stmt.where(ModuleVersion.publish_status == "approved")
    stmt = stmt.order_by(ModuleVersion.created_at.desc())
    result = await db.execute(stmt)
    return [ModuleVersionRead.model_validate(v) for v in result.scalars().all()]


@router.post(
    "/{module_id}/versions",
    response_model=ModuleVersionRead,
    status_code=201,
    tags=["modules"],
)
async def publish_module_version(
    module_id: str,
    body: ModuleVersionCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.EDITOR, Role.ADMIN),
):
    mod = await _scoped_module(db, module_id, current_user)
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")

    existing = await db.execute(
        select(ModuleVersion).where(
            ModuleVersion.module_id == module_id,
            ModuleVersion.version == body.version,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Version already exists")

    mv = ModuleVersion(
        module_id=module_id,
        version=body.version,
        changelog=body.changelog,
        metadata_=body.metadata,
        compatibility=body.compatibility,
        dependencies=body.dependencies,
        sbom_json=body.sbom_json,
        signature_b64=body.signature_b64,
        signing_key_id=body.signing_key_id,
        publish_status="pending_approval",
        requested_by_user_id=current_user.id,
    )
    apply_storage_placement(mv, body)
    db.add(mv)
    await db.flush()
    await _audit(
        db,
        action="publish_module_version",
        actor_user_id=current_user.id,
        module_id=module_id,
        module_version_id=mv.id,
        details={"version": body.version},
    )
    await _audit_unified(
        db,
        action="publish_module_version",
        actor_user_id=current_user.id,
        resource_id=module_id,
        details={"version": body.version, "module_version_id": mv.id},
    )
    background_tasks.add_task(
        notify_module_event,
        "module_version.pending_approval",
        {
            "module_id": module_id,
            "module_name": mod.name,
            "module_version_id": mv.id,
            "version": body.version,
            "user_id": current_user.id,
        },
    )
    await db.refresh(mv)
    return ModuleVersionRead.model_validate(mv)


@router.post(
    "/{module_id}/versions/{version_id}/upload",
    response_model=ModuleVersionRead,
    tags=["modules"],
)
async def upload_module_package(
    module_id: str,
    version_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.EDITOR, Role.ADMIN),
    file: UploadFile = File(...),
):
    require_org_for_write(current_user)
    mod = await _scoped_module(db, module_id, current_user)
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")
    mv_q = await db.execute(
        select(ModuleVersion).where(
            ModuleVersion.id == version_id, ModuleVersion.module_id == module_id
        )
    )
    mv = mv_q.scalar_one_or_none()
    if not mv:
        raise HTTPException(status_code=404, detail="Module version not found")
    if file.size is not None and file.size > MAX_MODULE_PACKAGE_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 200 MiB)")
    result = await attach_uploaded(
        db,
        mv,
        file,
        org_id=mod.organization_id,
        asset_type="module",
        asset_id=module_id,
        content_length=int(file.size) if file.size is not None else None,
        replace=True,
    )
    if MODULE_CONFIG.after_content_change is not None:
        MODULE_CONFIG.after_content_change(mv, current_user)
    await db.flush()
    await _audit(
        db,
        action="upload_module_package",
        actor_user_id=current_user.id,
        module_id=module_id,
        module_version_id=mv.id,
        details={"filename": file.filename, "bytes": result.file_size},
    )
    await _audit_unified(
        db,
        action="upload_module_package",
        actor_user_id=current_user.id,
        resource_id=module_id,
        details={
            "module_version_id": mv.id,
            "filename": file.filename,
            "bytes": result.file_size,
        },
    )
    background_tasks.add_task(
        notify_module_event,
        "module_version.package_uploaded",
        {
            "module_id": module_id,
            "module_name": mod.name,
            "module_version_id": mv.id,
            "version": mv.version,
            "user_id": current_user.id,
            "checksum_sha256": result.checksum_sha256,
        },
    )
    await db.refresh(mv)
    return ModuleVersionRead.model_validate(mv)


@router.post(
    "/{module_id}/versions/{version_id}/approve",
    response_model=ModuleVersionRead,
    tags=["modules"],
)
async def approve_module_version(
    module_id: str,
    version_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    require_org_for_write(current_user)
    mod = await _scoped_module(db, module_id, current_user)
    mv_q = await db.execute(
        select(ModuleVersion).where(
            ModuleVersion.id == version_id, ModuleVersion.module_id == module_id
        )
    )
    mv = mv_q.scalar_one_or_none()
    if not mod or not mv:
        raise HTTPException(status_code=404, detail="Module version not found")
    if not mv.storage_path:
        raise HTTPException(status_code=400, detail="Cannot approve version without uploaded package")
    mv.publish_status = "approved"
    mv.lifecycle_status = "published"
    mv.lifecycle_changed_at = datetime.now(timezone.utc)
    mv.lifecycle_changed_by = current_user.id
    mv.approved_by_user_id = current_user.id
    mv.approved_at = datetime.now(timezone.utc)
    mv.rejection_reason = None
    await db.flush()
    await _audit(
        db,
        action="approve_module_version",
        actor_user_id=current_user.id,
        module_id=module_id,
        module_version_id=mv.id,
    )
    await _audit_unified(
        db,
        action="approve_module_version",
        actor_user_id=current_user.id,
        resource_id=module_id,
        details={"module_version_id": mv.id, "version": mv.version},
    )
    background_tasks.add_task(
        notify_module_event,
        "module_version.approved",
        {
            "module_id": module_id,
            "module_name": mod.name,
            "module_version_id": mv.id,
            "version": mv.version,
            "approved_by_user_id": current_user.id,
        },
    )
    await db.refresh(mv)
    return ModuleVersionRead.model_validate(mv)


@router.post(
    "/{module_id}/versions/{version_id}/reject",
    response_model=ModuleVersionRead,
    tags=["modules"],
)
async def reject_module_version(
    module_id: str,
    version_id: str,
    body: ModuleDecision,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    require_org_for_write(current_user)
    mod = await _scoped_module(db, module_id, current_user)
    mv_q = await db.execute(
        select(ModuleVersion).where(
            ModuleVersion.id == version_id, ModuleVersion.module_id == module_id
        )
    )
    mv = mv_q.scalar_one_or_none()
    if not mod or not mv:
        raise HTTPException(status_code=404, detail="Module version not found")
    mv.publish_status = "rejected"
    mv.lifecycle_status = "retired"
    mv.lifecycle_changed_at = datetime.now(timezone.utc)
    mv.lifecycle_changed_by = current_user.id
    mv.approved_by_user_id = current_user.id
    mv.approved_at = datetime.now(timezone.utc)
    mv.rejection_reason = body.reason
    await db.flush()
    await _audit(
        db,
        action="reject_module_version",
        actor_user_id=current_user.id,
        module_id=module_id,
        module_version_id=mv.id,
        details={"reason": body.reason},
    )
    await _audit_unified(
        db,
        action="reject_module_version",
        actor_user_id=current_user.id,
        resource_id=module_id,
        details={"module_version_id": mv.id, "reason": body.reason},
    )
    background_tasks.add_task(
        notify_module_event,
        "module_version.rejected",
        {
            "module_id": module_id,
            "module_name": mod.name,
            "module_version_id": mv.id,
            "version": mv.version,
            "rejected_by_user_id": current_user.id,
            "reason": body.reason,
        },
    )
    await db.refresh(mv)
    return ModuleVersionRead.model_validate(mv)


@router.get("/{module_id}/versions/{version_id}/download-url", tags=["modules"])
async def get_module_package_download_url(
    module_id: str,
    version_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mod = await _scoped_module(db, module_id, current_user)
    mv_q = await db.execute(
        select(ModuleVersion).where(
            ModuleVersion.id == version_id, ModuleVersion.module_id == module_id
        )
    )
    mv = mv_q.scalar_one_or_none()
    if not mod or not mv:
        raise HTTPException(status_code=404, detail="Module version not found")
    if MODULE_CONFIG.authorize_content_download is not None:
        MODULE_CONFIG.authorize_content_download(mv, current_user)
    try:
        download_url = await presign_download(mv)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail="No package uploaded for this version",
        ) from exc
    await _audit(
        db,
        action="download_module_package",
        actor_user_id=current_user.id,
        module_id=module_id,
        module_version_id=version_id,
    )
    return {"url": download_url}


@router.patch(
    "/{module_id}/versions/{version_id}/supply-chain",
    response_model=ModuleVersionRead,
    tags=["modules"],
)
async def patch_module_supply_chain(
    module_id: str,
    version_id: str,
    body: ModuleSupplyChainPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.EDITOR, Role.ADMIN),
):
    require_org_for_write(current_user)
    if not await _scoped_module(db, module_id, current_user):
        raise HTTPException(status_code=404, detail="Module not found")
    mv_q = await db.execute(
        select(ModuleVersion).where(
            ModuleVersion.id == version_id, ModuleVersion.module_id == module_id
        )
    )
    mv = mv_q.scalar_one_or_none()
    if not mv:
        raise HTTPException(status_code=404, detail="Module version not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(mv, k, v)
    await db.flush()
    await _audit_unified(
        db,
        action="module.supply_chain.update",
        actor_user_id=current_user.id,
        resource_id=module_id,
        details={"version_id": version_id, "fields": sorted(data.keys())},
    )
    await db.refresh(mv)
    return ModuleVersionRead.model_validate(mv)


@router.post(
    "/{module_id}/versions/{version_id}/verify-signature",
    response_model=ModuleVerifySignatureResponse,
    tags=["modules"],
)
async def verify_module_version_signature(
    module_id: str,
    version_id: str,
    body: ModuleVerifySignatureRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not await _scoped_module(db, module_id, current_user):
        raise HTTPException(status_code=404, detail="Module not found")
    mv_q = await db.execute(
        select(ModuleVersion).where(
            ModuleVersion.id == version_id, ModuleVersion.module_id == module_id
        )
    )
    mv = mv_q.scalar_one_or_none()
    if not mv:
        raise HTTPException(status_code=404, detail="Module version not found")
    if body.algorithm != "ed25519":
        raise HTTPException(status_code=400, detail="Only algorithm=ed25519 is supported")
    if not mv.checksum_sha256:
        return ModuleVerifySignatureResponse(valid=False, message="", detail="No checksum_sha256 on version")
    if not mv.signature_b64:
        return ModuleVerifySignatureResponse(valid=False, message="", detail="No signature_b64 stored on version")
    message = f"sha256:{mv.checksum_sha256}".encode("utf-8")
    try:
        sig = base64.b64decode(mv.signature_b64, validate=True)
    except Exception:
        return ModuleVerifySignatureResponse(valid=False, message="", detail="Invalid base64 signature")
    try:
        pub = load_pem_public_key(body.public_key_pem.encode("utf-8"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid public_key_pem: {e}") from e
    if not isinstance(pub, Ed25519PublicKey):
        raise HTTPException(status_code=400, detail="PEM key must be an Ed25519 public key")
    try:
        pub.verify(sig, message)
    except Exception:
        return ModuleVerifySignatureResponse(
            valid=False, message=message.decode(), detail="Signature mismatch"
        )
    return ModuleVerifySignatureResponse(valid=True, message=message.decode(), detail=None)
