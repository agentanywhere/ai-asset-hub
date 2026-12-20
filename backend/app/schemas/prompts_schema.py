from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.version_patch_schema import StoragePlacementFields, VersionPatchBase


class PromptVersionCreate(StoragePlacementFields):
    model_config = ConfigDict(extra="forbid")

    version: str
    changelog: str | None = None
    template: str
    variables: list[str] | None = None
    metadata: dict[str, Any] | None = None


class PromptVersionPatch(VersionPatchBase):
    # template is accepted only so the route can return the content-field 409.
    template: str | None = None
    variables: list[str] | None = None


class PromptVersionRead(StoragePlacementFields):
    """Use validation_alias so `metadata` JSON does not read SQLAlchemy Base.metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    prompt_id: str
    version: str
    changelog: str | None = None
    template: str
    variables: list | None
    metadata: dict | None = Field(default=None, validation_alias="metadata_")
    content_kind: str | None = None
    lifecycle_status: str | None = None
    created_at: datetime


class PromptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    initial_version: PromptVersionCreate | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    project_id: str | None = None


class PromptPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    owner: str | None = None
    tags: list[str] | None = None
    data_sensitivity: str | None = None
    export_controlled: bool | None = None
    project_id: str | None = None


class PromptRead(BaseModel):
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
    versions: list[PromptVersionRead] = []

    class Config:
        from_attributes = True


class PromptPreviewRequest(BaseModel):
    variables: dict[str, Any] = Field(default_factory=dict)
    version: str | None = Field(None, description="Semantic version label; defaults to latest")


class PromptPreviewResponse(BaseModel):
    rendered: str
    version_used: str
