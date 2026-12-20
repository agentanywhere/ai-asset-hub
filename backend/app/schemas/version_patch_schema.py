"""Shared fields accepted by version metadata PATCH schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StoragePlacementFields(BaseModel):
    """Optional per-version object-storage placement."""

    model_config = ConfigDict(extra="forbid")

    storage_backend: str | None = Field(None, max_length=32)
    storage_bucket: str | None = Field(None, max_length=255)
    storage_region: str | None = Field(None, max_length=64)

    @field_validator("storage_backend", "storage_bucket", "storage_region")
    @classmethod
    def placement_values_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("storage placement values must not be blank")
        return cleaned


class VersionPatchBase(StoragePlacementFields):
    """Common patch surface.

    Content fields are declared so the API can return the version-specific 409
    contract instead of a generic validation error. The handler never applies
    them and directs callers to the content routes.
    """

    version: str | None = None
    changelog: str | None = None
    metadata: dict[str, Any] | None = None

    # Declared on the shared base so a published version gives the same 409
    # contract even when a field is not meaningful for that asset type.
    framework: str | None = None
    task: str | None = None
    type: str | None = None
    format: str | None = None

    content_kind: str | None = None
    storage_path: str | None = None
    external_uri: str | None = None
    artifact_id: str | None = None
    inline_content: str | None = None
    endpoint_url: str | None = None
    checksum_sha256: str | None = None
    checksum_verified_at: datetime | None = None
    file_size: int | None = None
    content_type: str | None = None
    media_type: str | None = None
