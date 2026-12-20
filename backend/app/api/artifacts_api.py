"""Artifacts API: factory-generated CRUD/versions/content plus legacy upload route."""
import hashlib
import io
import logging
from pathlib import Path

from fastapi import Depends, File, HTTPException, UploadFile
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api._asset_router import build_asset_router
from app.api.asset_configs import ARTIFACT_CONFIG
from app.core.audit import record_audit_event
from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.core.org_quotas import ensure_storage_headroom
from app.core.tenancy import catalog_asset_scope
from app.models import Organization, User, Role
from app.models.artifact_asset import ArtifactAsset, ArtifactVersion
from app.schemas.artifacts_schema import ArtifactRead

router = build_asset_router(ARTIFACT_CONFIG)
log = logging.getLogger(__name__)

MAX_FILE_SIZE = 100 * 1024 * 1024  # 100 MiB


def _object_key(artifact_id: str, version: str, filename: str) -> str:
    return f"artifacts/{artifact_id}/{version}/{filename}"


@router.post("/{artifact_id}/upload", response_model=ArtifactRead, tags=["artifacts"])
async def upload_artifact_file(
    artifact_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = require_roles(Role.EDITOR, Role.ADMIN),
):
    """Legacy single-file upload that auto-creates a version.

    Kept for back-compat. Prefer the versioned content routes:
    POST /{id}/versions, then POST /{id}/versions/{vid}/content/upload.
    """
    from app.core.storage import ensure_bucket, put_object

    result = await db.execute(
        select(ArtifactAsset).where(
            and_(
                ArtifactAsset.id == artifact_id,
                catalog_asset_scope(ArtifactAsset.organization_id, ArtifactAsset.project_id, user),
            )
        )
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Artifact not found")

    content = await file.read()
    size = len(content)
    if size > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File too large (max 100 MiB)")
    prev = asset.file_size or 0
    delta = size - prev
    await ensure_storage_headroom(db, asset.organization_id, delta_bytes=delta)

    version_count = (
        await db.execute(
            select(func.count())
            .select_from(ArtifactVersion)
            .where(ArtifactVersion.artifact_id == artifact_id)
        )
    ).scalar_one()
    version_label = f"{int(version_count) + 1}.0"
    filename = Path(file.filename or "file").name or "file"
    object_key = _object_key(artifact_id, version_label, filename)
    checksum = hashlib.sha256(content).hexdigest()

    ensure_bucket()
    kms_ref: str | None = None
    if asset.organization_id:
        org_row = await db.get(Organization, asset.organization_id)
        if org_row:
            kms_ref = org_row.kms_key_reference
    put_object(
        object_key,
        io.BytesIO(content),
        size,
        content_type=file.content_type or "application/octet-stream",
        kms_key_reference=kms_ref,
    )
    db.add(
        ArtifactVersion(
            artifact_id=artifact_id,
            version=version_label,
            content_kind="uploaded",
            storage_path=object_key,
            file_size=size,
            content_type=file.content_type or "application/octet-stream",
            checksum_sha256=checksum,
        )
    )
    asset.storage_path = object_key
    asset.file_size = size
    asset.content_type = file.content_type or "application/octet-stream"
    await db.flush()
    await record_audit_event(
        db,
        action="artifact.content.upload",
        resource_type="artifact",
        resource_id=artifact_id,
        actor_user_id=user.id,
        details={
            "version": version_label,
            "object_key": object_key,
            "legacy_route": True,
        },
    )
    from sqlalchemy.orm import selectinload

    loaded = (
        await db.execute(
            select(ArtifactAsset)
            .options(selectinload(ArtifactAsset.versions))
            .where(ArtifactAsset.id == artifact_id)
        )
    ).scalar_one()
    return ArtifactRead.model_validate(loaded)


@router.get("/{artifact_id}/download-url", tags=["artifacts"])
async def get_artifact_download_url(
    artifact_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Legacy download URL for the denormalised storage_path on the asset row."""
    from app.core.catalog_access import catalog_access_predicate
    from app.core.storage import get_presigned_download_url

    result = await db.execute(
        select(ArtifactAsset).where(
            and_(
                ArtifactAsset.id == artifact_id,
                catalog_access_predicate(
                    ArtifactAsset.organization_id,
                    ArtifactAsset.project_id,
                    ArtifactAsset.id,
                    ArtifactAsset.approval_status,
                    "artifact",
                    user,
                    archived_at_column=ArtifactAsset.archived_at,
                ),
            )
        )
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Artifact not found")
    if not asset.storage_path:
        raise HTTPException(status_code=404, detail="No file uploaded for this artifact")
    return {"url": get_presigned_download_url(asset.storage_path)}
