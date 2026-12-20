from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas.version_patch_schema import StoragePlacementFields, VersionPatchBase


class ArtifactVersionCreate(StoragePlacementFields):
    model_config = ConfigDict(extra="forbid")

    version: str
    changelog: str | None = None
    metadata: dict[str, Any] | None = None


class ArtifactVersionPatch(VersionPatchBase):
    pass


class ArtifactVersionRead(StoragePlacementFields):
    model_config = ConfigDict(from_attributes=True)

    id: str
    artifact_id: str
    version: str
    changelog: str | None = None
    metadata_: dict[str, Any] | None = None
    content_kind: str | None = None
    storage_path: str | None = None
    external_uri: str | None = None
    checksum_sha256: str | None = None
    file_size: int | None = None
    content_type: str | None = None
    lifecycle_status: str | None = None
    created_at: datetime


class ArtifactPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    owner: str | None = None
    type: str | None = None
    tags: list[str] | None = None
    data_sensitivity: str | None = None
    export_controlled: bool | None = None
    project_id: str | None = None


class ArtifactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    owner: str | None = None
    type: str | None = None  # weights, embeddings, checkpoint
    tags: list[str] | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    project_id: str | None = None


class ArtifactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    owner: str | None
    tags: list[str] | None
    type_: str | None = None
    storage_path: str | None = None
    file_size: int | None = None
    content_type: str | None = None
    metadata_: dict[str, Any] | None = None
    organization_id: str | None = None
    project_id: str | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    approval_status: str = "approved"
    approval_notes: str | None = None
    approved_at: datetime | None = None
    approved_by_user_id: str | None = None
    eu_ai_act_risk_category: str | None = None
    governance_attestation: dict[str, Any] | None = None
    archived_at: datetime | None = None
    archived_by_user_id: str | None = None
    archive_reason: str | None = None
    created_at: datetime
    versions: list[ArtifactVersionRead] = []
