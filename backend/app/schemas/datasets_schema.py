from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from app.schemas.version_patch_schema import StoragePlacementFields, VersionPatchBase


class DatasetVersionCreate(StoragePlacementFields):
    model_config = ConfigDict(extra="forbid")

    version: str
    changelog: str | None = None
    type: str | None = None
    format: str | None = None
    storage_path: str | None = None
    metadata: dict[str, Any] | None = None


class DatasetVersionPatch(VersionPatchBase):
    type: str | None = None
    format: str | None = None


class DatasetVersionRead(StoragePlacementFields):
    id: str
    dataset_id: str
    version: str
    changelog: str | None = None
    type: str | None = None
    format: str | None = None
    storage_path: str | None
    content_kind: str | None = None
    external_uri: str | None = None
    artifact_id: str | None = None
    checksum_sha256: str | None = None
    checksum_verified_at: datetime | None = None
    file_size: int | None = None
    content_type: str | None = None
    lifecycle_status: str | None = None
    metadata: dict | None
    created_at: datetime

    class Config:
        from_attributes = True

    @model_validator(mode="before")
    @classmethod
    def map_orm_fields(cls, data: Any) -> Any:
        if hasattr(data, "type_"):
            return {
                "id": data.id,
                "dataset_id": data.dataset_id,
                "version": data.version,
                "changelog": getattr(data, "changelog", None),
                "type": getattr(data, "type_", None),
                "format": getattr(data, "format_", None),
                "storage_path": data.storage_path
                or getattr(data, "legacy_storage_path", None),
                "storage_backend": getattr(data, "storage_backend", None),
                "storage_bucket": getattr(data, "storage_bucket", None),
                "storage_region": getattr(data, "storage_region", None),
                "content_kind": getattr(data, "content_kind", None),
                "external_uri": getattr(data, "external_uri", None),
                "artifact_id": getattr(data, "artifact_id", None),
                "checksum_sha256": getattr(data, "checksum_sha256", None),
                "checksum_verified_at": getattr(
                    data, "checksum_verified_at", None
                ),
                "file_size": getattr(data, "file_size", None),
                "content_type": getattr(data, "content_type", None),
                "lifecycle_status": getattr(data, "lifecycle_status", None),
                "metadata": data.metadata_,
                "created_at": data.created_at,
            }
        return data


class DatasetPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    data_sensitivity: str | None = None
    export_controlled: bool | None = None
    project_id: str | None = None


class DatasetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    initial_version: DatasetVersionCreate | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    project_id: str | None = None


class DatasetRead(BaseModel):
    id: str
    name: str
    description: str | None
    owner: str | None
    tags: list[str] | None = None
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
    versions: list[DatasetVersionRead] = []

    class Config:
        from_attributes = True
