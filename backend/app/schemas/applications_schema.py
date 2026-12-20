from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.version_patch_schema import StoragePlacementFields, VersionPatchBase


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    task: str | None = None
    framework: str | None = None
    license: str | None = None
    status: str | None = None
    metadata: dict[str, Any] | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    project_id: str | None = None


class ApplicationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    task: str | None = None
    framework: str | None = None
    license: str | None = None
    status: str | None = None
    metadata: dict[str, Any] | None = None
    data_sensitivity: str | None = None
    export_controlled: bool | None = None
    project_id: str | None = None
    eu_ai_act_risk_category: str | None = Field(None, max_length=64)
    governance_attestation: dict[str, Any] | None = None


class ApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    owner: str | None
    tags: list[str] | None
    task: str | None = None
    framework: str | None = None
    license: str | None = None
    status: str | None = None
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
    versions: list["ApplicationVersionRead"] = []


class ApplicationVersionCreate(StoragePlacementFields):
    model_config = ConfigDict(extra="forbid")

    version: str
    changelog: str | None = None
    metadata: dict[str, Any] | None = None
    deployment_environment: str | None = None


class ApplicationVersionPatch(VersionPatchBase):
    deployment_environment: str | None = None


class ApplicationVersionRead(StoragePlacementFields):
    model_config = ConfigDict(from_attributes=True)

    id: str
    application_id: str
    version: str
    changelog: str | None = None
    metadata_: dict[str, Any] | None = Field(None, validation_alias="metadata_")
    deployment_environment: str | None = None
    content_kind: str | None = None
    storage_path: str | None = None
    external_uri: str | None = None
    artifact_id: str | None = None
    endpoint_url: str | None = None
    checksum_sha256: str | None = None
    file_size: int | None = None
    content_type: str | None = None
    lifecycle_status: str | None = None
    created_at: datetime
