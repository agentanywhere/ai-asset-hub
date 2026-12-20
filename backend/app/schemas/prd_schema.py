from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import Any


class LineageEdgeCreate(BaseModel):
    from_asset_type: str = Field(min_length=1, max_length=32)
    from_asset_id: str = Field(min_length=1, max_length=36)
    to_asset_type: str = Field(min_length=1, max_length=32)
    to_asset_id: str = Field(min_length=1, max_length=36)
    relation: str = Field(min_length=1, max_length=64)


class LineageEdgeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    from_asset_type: str
    from_asset_id: str
    to_asset_type: str
    to_asset_id: str
    relation: str
    created_at: datetime


class LineageNode(BaseModel):
    asset_type: str
    id: str
    name: str


class LineageGraphRead(BaseModel):
    center_type: str
    center_id: str
    edges: list[LineageEdgeRead]
    nodes: list[LineageNode]


class FeaturedPinCreate(BaseModel):
    asset_type: str = Field(min_length=1, max_length=32)
    asset_id: str = Field(min_length=1, max_length=36)
    sort_order: int = 0


class FeaturedPinRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    asset_type: str
    asset_id: str
    sort_order: int
    created_at: datetime


class ExperimentRunCreate(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    name: str
    status: str = "pending"
    model_id: str | None = None
    dataset_id: str | None = None
    project_id: str | None = None
    organization_id: str | None = None
    params: dict[str, Any] | None = None
    metrics: dict[str, Any] | None = None


class ExperimentRunRead(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), from_attributes=True)

    id: str
    name: str
    status: str
    model_id: str | None
    dataset_id: str | None
    project_id: str | None
    organization_id: str | None
    params: dict[str, Any] | None
    metrics: dict[str, Any] | None
    created_by_user_id: str | None
    created_at: datetime
    updated_at: datetime


class EvaluationRunCreate(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    name: str
    benchmark_name: str | None = None
    benchmark_preset_id: str | None = None
    promotion_gate: dict[str, Any] | None = None
    model_id: str | None = None
    dataset_id: str | None = None
    prompt_id: str | None = None
    organization_id: str | None = None
    passed: bool | None = None
    metrics: dict[str, Any] | None = None
    details: dict[str, Any] | None = None


class EvaluationRunRead(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), from_attributes=True)

    id: str
    organization_id: str | None
    name: str
    benchmark_name: str | None
    benchmark_preset_id: str | None
    promotion_gate: dict[str, Any] | None
    model_id: str | None
    dataset_id: str | None
    prompt_id: str | None
    passed: bool | None
    metrics: dict[str, Any] | None
    details: dict[str, Any] | None
    created_by_user_id: str | None
    created_at: datetime
    updated_at: datetime


class DiscoveryAssistRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class DiscoveryAssistResponse(BaseModel):
    suggested_q: str
    note: str | None = None


class ExperimentRunPatch(BaseModel):
    status: str | None = None
    params: dict[str, Any] | None = None
    metrics: dict[str, Any] | None = None


class EvaluationRunPatch(BaseModel):
    passed: bool | None = None
    metrics: dict[str, Any] | None = None
    details: dict[str, Any] | None = None
    benchmark_preset_id: str | None = None
    promotion_gate: dict[str, Any] | None = None


class BenchmarkPresetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str | None
    slug: str
    name: str
    description: str | None
    preset_config: dict[str, Any] | None
    preset_kind: str
    canonical_harness_slug: str | None
    created_at: datetime
    updated_at: datetime


class BenchmarkPresetCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    preset_config: dict[str, Any] | None = None
