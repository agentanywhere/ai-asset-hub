"""Typed response models for AI Asset Hub API responses.

All models are plain dataclasses and carry a ``from_dict`` class method so you
can convert the raw ``dict`` returned by ``Client`` methods without adding any
extra dependency.

Usage::

    from ai_asset_hub import Client
    from ai_asset_hub.models import Model, Page

    client = Client(api_key="ahub_...")
    page = Page[Model].from_dict(client.list_models(), item_cls=Model)
    for model in page.items:
        print(model.id, model.name)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Generic page envelope
# ---------------------------------------------------------------------------

@dataclass
class Page(Generic[T]):
    """Standard paginated list envelope returned by all catalogue list endpoints."""

    items: list[T]
    total: int
    skip: int = 0
    limit: int = 50

    @classmethod
    def from_dict(cls, data: dict[str, Any], item_cls: type[T]) -> "Page[T]":
        raw = data if isinstance(data, dict) else {}
        items_raw = raw.get("items", raw if isinstance(raw.get("items"), list) else [])
        if not isinstance(items_raw, list):
            items_raw = []
        return cls(
            items=[item_cls.from_dict(i) for i in items_raw],
            total=raw.get("total", len(items_raw)),
            skip=raw.get("skip", 0),
            limit=raw.get("limit", 50),
        )


# ---------------------------------------------------------------------------
# Shared base
# ---------------------------------------------------------------------------

@dataclass
class _AssetBase:
    id: str = ""
    name: str = ""
    description: str | None = None
    owner: str | None = None
    tags: list[str] = field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None
    archived_at: str | None = None
    approval_status: str | None = None
    organization_id: str | None = None
    project_id: str | None = None

    @classmethod
    def _base_fields(cls, d: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": d.get("id", ""),
            "name": d.get("name", ""),
            "description": d.get("description"),
            "owner": d.get("owner"),
            "tags": d.get("tags") or [],
            "created_at": d.get("created_at"),
            "updated_at": d.get("updated_at"),
            "archived_at": d.get("archived_at"),
            "approval_status": d.get("approval_status"),
            "organization_id": d.get("organization_id"),
            "project_id": d.get("project_id"),
        }


@dataclass
class _VersionBase:
    id: str = ""
    version: str = ""
    lifecycle_status: str = "draft"
    created_at: str | None = None
    updated_at: str | None = None
    content_kind: str | None = None
    storage_path: str | None = None
    external_uri: str | None = None
    checksum_sha256: str | None = None
    file_size: int | None = None
    content_type: str | None = None

    @classmethod
    def _version_fields(cls, d: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": d.get("id", ""),
            "version": d.get("version", ""),
            "lifecycle_status": d.get("lifecycle_status", "draft"),
            "created_at": d.get("created_at"),
            "updated_at": d.get("updated_at"),
            "content_kind": d.get("content_kind"),
            "storage_path": d.get("storage_path"),
            "external_uri": d.get("external_uri"),
            "checksum_sha256": d.get("checksum_sha256"),
            "file_size": d.get("file_size"),
            "content_type": d.get("content_type"),
        }


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

@dataclass
class ModelVersion(_VersionBase):
    model_id: str = ""
    framework: str | None = None
    task: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ModelVersion":
        return cls(
            **cls._version_fields(d),
            model_id=d.get("model_id", ""),
            framework=d.get("framework"),
            task=d.get("task"),
            metadata=d.get("metadata") or {},
        )


@dataclass
class Model(_AssetBase):
    license: str | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    is_public: bool = False
    versions: list[ModelVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Model":
        return cls(
            **cls._base_fields(d),
            license=d.get("license"),
            data_sensitivity=d.get("data_sensitivity"),
            export_controlled=bool(d.get("export_controlled", False)),
            is_public=bool(d.get("is_public", False)),
            versions=[ModelVersion.from_dict(v) for v in (d.get("versions") or [])],
        )


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

@dataclass
class DatasetVersion(_VersionBase):
    dataset_id: str = ""
    type: str | None = None
    format: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DatasetVersion":
        return cls(
            **cls._version_fields(d),
            dataset_id=d.get("dataset_id", ""),
            type=d.get("type"),
            format=d.get("format"),
            metadata=d.get("metadata") or {},
        )


@dataclass
class Dataset(_AssetBase):
    data_sensitivity: str | None = None
    export_controlled: bool = False
    versions: list[DatasetVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Dataset":
        return cls(
            **cls._base_fields(d),
            data_sensitivity=d.get("data_sensitivity"),
            export_controlled=bool(d.get("export_controlled", False)),
            versions=[DatasetVersion.from_dict(v) for v in (d.get("versions") or [])],
        )


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

@dataclass
class PromptVersion(_VersionBase):
    prompt_id: str = ""
    template: str | None = None
    variables: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PromptVersion":
        return cls(
            **cls._version_fields(d),
            prompt_id=d.get("prompt_id", ""),
            template=d.get("template"),
            variables=d.get("variables") or [],
            metadata=d.get("metadata") or {},
        )


@dataclass
class Prompt(_AssetBase):
    data_sensitivity: str | None = None
    export_controlled: bool = False
    versions: list[PromptVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Prompt":
        return cls(
            **cls._base_fields(d),
            data_sensitivity=d.get("data_sensitivity"),
            export_controlled=bool(d.get("export_controlled", False)),
            versions=[PromptVersion.from_dict(v) for v in (d.get("versions") or [])],
        )


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

@dataclass
class ApplicationVersion(_VersionBase):
    application_id: str = ""
    changelog: str | None = None
    deployment_environment: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ApplicationVersion":
        return cls(
            **cls._version_fields(d),
            application_id=d.get("application_id", ""),
            changelog=d.get("changelog"),
            deployment_environment=d.get("deployment_environment"),
            metadata=d.get("metadata") or {},
        )


@dataclass
class Application(_AssetBase):
    task: str | None = None
    framework: str | None = None
    license: str | None = None
    status: str | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    versions: list[ApplicationVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Application":
        return cls(
            **cls._base_fields(d),
            task=d.get("task"),
            framework=d.get("framework"),
            license=d.get("license"),
            status=d.get("status"),
            data_sensitivity=d.get("data_sensitivity"),
            export_controlled=bool(d.get("export_controlled", False)),
            versions=[ApplicationVersion.from_dict(v) for v in (d.get("versions") or [])],
        )


# ---------------------------------------------------------------------------
# Tool
# ---------------------------------------------------------------------------

@dataclass
class ToolVersion(_VersionBase):
    tool_id: str = ""
    changelog: str | None = None
    deployment_environment: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ToolVersion":
        return cls(
            **cls._version_fields(d),
            tool_id=d.get("tool_id", ""),
            changelog=d.get("changelog"),
            deployment_environment=d.get("deployment_environment"),
            metadata=d.get("metadata") or {},
        )


@dataclass
class Tool(_AssetBase):
    type: str | None = None
    task: str | None = None
    framework: str | None = None
    license: str | None = None
    status: str | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    versions: list[ToolVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Tool":
        return cls(
            **cls._base_fields(d),
            type=d.get("type"),
            task=d.get("task"),
            framework=d.get("framework"),
            license=d.get("license"),
            status=d.get("status"),
            data_sensitivity=d.get("data_sensitivity"),
            export_controlled=bool(d.get("export_controlled", False)),
            versions=[ToolVersion.from_dict(v) for v in (d.get("versions") or [])],
        )


# ---------------------------------------------------------------------------
# Artifact
# ---------------------------------------------------------------------------

@dataclass
class ArtifactVersion(_VersionBase):
    artifact_id: str = ""
    changelog: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ArtifactVersion":
        return cls(
            **cls._version_fields(d),
            artifact_id=d.get("artifact_id", ""),
            changelog=d.get("changelog"),
            metadata=d.get("metadata") or {},
        )


@dataclass
class Artifact(_AssetBase):
    type: str | None = None
    data_sensitivity: str | None = None
    export_controlled: bool = False
    versions: list[ArtifactVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Artifact":
        return cls(
            **cls._base_fields(d),
            type=d.get("type"),
            data_sensitivity=d.get("data_sensitivity"),
            export_controlled=bool(d.get("export_controlled", False)),
            versions=[ArtifactVersion.from_dict(v) for v in (d.get("versions") or [])],
        )


# ---------------------------------------------------------------------------
# Module
# ---------------------------------------------------------------------------

@dataclass
class ModuleVersion:
    id: str = ""
    module_id: str = ""
    version: str = ""
    publish_status: str = "pending_approval"
    changelog: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    compatibility: dict[str, Any] = field(default_factory=dict)
    dependencies: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ModuleVersion":
        return cls(
            id=d.get("id", ""),
            module_id=d.get("module_id", ""),
            version=d.get("version", ""),
            publish_status=d.get("publish_status", "pending_approval"),
            changelog=d.get("changelog"),
            created_at=d.get("created_at"),
            updated_at=d.get("updated_at"),
            compatibility=d.get("compatibility") or {},
            dependencies=d.get("dependencies") or [],
        )


@dataclass
class Module(_AssetBase):
    org_scope: str | None = None
    project_scope: str | None = None
    visibility: str | None = None
    versions: list[ModuleVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Module":
        return cls(
            **cls._base_fields(d),
            org_scope=d.get("org_scope"),
            project_scope=d.get("project_scope"),
            visibility=d.get("visibility"),
            versions=[ModuleVersion.from_dict(v) for v in (d.get("versions") or [])],
        )


__all__ = [
    "Page",
    "Model",
    "ModelVersion",
    "Dataset",
    "DatasetVersion",
    "Prompt",
    "PromptVersion",
    "Application",
    "ApplicationVersion",
    "Tool",
    "ToolVersion",
    "Artifact",
    "ArtifactVersion",
    "Module",
    "ModuleVersion",
]
