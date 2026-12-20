from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.version_patch_schema import StoragePlacementFields, VersionPatchBase


class ModuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    org_scope: str | None = None
    project_scope: str | None = None
    visibility: str = "private"
    project_id: str | None = None


class ModuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: str | None
    owner: str | None
    tags: list[str] | None
    org_scope: str | None
    project_scope: str | None
    visibility: str
    created_by_user_id: str | None
    organization_id: str | None = None
    project_id: str | None = None
    approval_status: str = "approved"
    archived_at: datetime | None = None
    archived_by_user_id: str | None = None
    archive_reason: str | None = None
    created_at: datetime


class ModulePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    org_scope: str | None = None
    project_scope: str | None = None
    visibility: str | None = None
    project_id: str | None = None


class ModuleVersionCreate(StoragePlacementFields):
    model_config = ConfigDict(extra="forbid")

    version: str
    changelog: str | None = None
    metadata: dict[str, Any] | None = None
    compatibility: dict[str, Any] | None = None
    dependencies: list[dict[str, Any]] | None = None
    sbom_json: dict[str, Any] | None = None
    signature_b64: str | None = None
    signing_key_id: str | None = None


class ModuleVersionPatch(VersionPatchBase):
    compatibility: dict[str, Any] | None = None
    dependencies: list[dict[str, Any]] | None = None
    sbom_json: dict[str, Any] | None = None
    signature_b64: str | None = None
    signing_key_id: str | None = None


class ModuleVersionRead(StoragePlacementFields):
    model_config = ConfigDict(from_attributes=True)
    id: str
    module_id: str
    version: str
    changelog: str | None
    metadata: dict[str, Any] | None = Field(None, validation_alias="metadata_")
    compatibility: dict[str, Any] | None
    dependencies: list | None
    content_kind: str | None = None
    checksum_sha256: str | None
    storage_path: str | None
    external_uri: str | None = None
    artifact_id: str | None = None
    checksum_verified_at: datetime | None = None
    file_size: int | None
    content_type: str | None
    media_type: str | None = None
    publish_status: str
    requested_by_user_id: str | None
    approved_by_user_id: str | None
    approved_at: datetime | None
    rejection_reason: str | None
    sbom_json: dict[str, Any] | None = None
    signature_b64: str | None = None
    signing_key_id: str | None = None
    lifecycle_status: str | None = None
    created_at: datetime


class ModuleSupplyChainPatch(BaseModel):
    sbom_json: dict[str, Any] | None = None
    signature_b64: str | None = None
    signing_key_id: str | None = None


class ModuleVerifySignatureRequest(BaseModel):
    """Verify detached Ed25519 signature over UTF-8 message \"sha256:<checksum>\"."""

    public_key_pem: str = Field(min_length=32)
    algorithm: str = "ed25519"


class ModuleVerifySignatureResponse(BaseModel):
    valid: bool
    message: str
    detail: str | None = None


class ModuleDecision(BaseModel):
    reason: str | None = None


class ModuleAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    module_id: str | None
    module_version_id: str | None
    actor_user_id: str | None
    action: str
    details: dict | None
    created_at: datetime


class PendingModuleApprovalRead(BaseModel):
    id: str
    module_id: str
    module_name: str
    version: str
    requested_by_user_id: str | None
    created_at: datetime

    class Config:
        from_attributes = True
