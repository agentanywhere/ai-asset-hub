from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.version_patch_schema import StoragePlacementFields, VersionPatchBase


class ModelVersionCreate(StoragePlacementFields):
    model_config = ConfigDict(protected_namespaces=(), extra="forbid")

    version: str
    changelog: str | None = None
    framework: str | None = None
    task: str | None = None
    metadata: dict[str, Any] | None = None


class ModelVersionPatch(VersionPatchBase):
    framework: str | None = None
    task: str | None = None


class ModelVersionRead(StoragePlacementFields):
    model_config = ConfigDict(protected_namespaces=(), from_attributes=True)

    id: str
    model_id: str
    version: str
    changelog: str | None = None
    framework: str | None
    task: str | None
    metadata: dict | None = Field(None, validation_alias="metadata_")
    content_kind: str | None = None
    storage_path: str | None = None
    external_uri: str | None = None
    artifact_id: str | None = None
    checksum_sha256: str | None = None
    checksum_verified_at: datetime | None = None
    file_size: int | None = None
    content_type: str | None = None
    lifecycle_status: str | None = None
    created_at: datetime


class ModelCreate(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), extra="forbid")

    name: str
    description: str | None = None
    owner: str | None = None
    license: str | None = None
    tags: list[str] | None = None
    model_card: dict[str, Any] | None = None
    initial_version: ModelVersionCreate | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    project_id: str | None = None
    jurisdiction: str | None = Field(None, max_length=2, description="ISO-3166-1 alpha-2, e.g. IN")
    data_residency_region: str | None = Field(None, max_length=128)
    sovereignty_class: str | None = Field(None, max_length=48)
    is_public: bool = False


class ModelRead(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), from_attributes=True)

    id: str
    name: str
    description: str | None
    owner: str | None
    license: str | None
    tags: list[str] | None = None
    model_card: dict[str, Any] | None = None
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
    jurisdiction: str | None = None
    data_residency_region: str | None = None
    sovereignty_class: str | None = None
    is_public: bool = False
    created_at: datetime
    versions: list[ModelVersionRead] = []


class ModelPatch(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), extra="forbid")

    name: str | None = None
    description: str | None = None
    owner: str | None = None
    license: str | None = None
    tags: list[str] | None = None
    model_card: dict[str, Any] | None = None
    data_sensitivity: str | None = None
    export_controlled: bool | None = None
    project_id: str | None = None
    eu_ai_act_risk_category: str | None = Field(None, max_length=64)
    governance_attestation: dict[str, Any] | None = None
    jurisdiction: str | None = Field(None, max_length=2)
    data_residency_region: str | None = Field(None, max_length=128)
    sovereignty_class: str | None = Field(None, max_length=48)
    is_public: bool | None = None
