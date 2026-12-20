"""Lineage, discovery pins, experiments, evaluations and projects."""
from sqlalchemy import String, Text, ForeignKey, Integer, Boolean, DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import TimestampMixin, generate_uuid
from ..core.database import Base


class BenchmarkPreset(Base, TimestampMixin):
    """Named benchmark templates for evaluation runs (global or org-scoped)."""

    __tablename__ = "benchmark_presets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    preset_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    preset_kind: Mapped[str] = mapped_column(String(32), default="template", nullable=False)
    canonical_harness_slug: Mapped[str | None] = mapped_column(String(64), nullable=True)


class FeaturedPin(Base):
    """Curated assets shown on the discovery dashboard."""

    __tablename__ = "featured_pins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    asset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LineageEdge(Base):
    __tablename__ = "asset_lineage_edges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    from_asset_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    from_asset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    to_asset_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    to_asset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    relation: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    max_catalog_assets: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ExperimentRun(Base, TimestampMixin):
    __tablename__ = "experiment_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    model_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("model_assets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    dataset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("dataset_assets.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    params: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class EvaluationRun(Base, TimestampMixin):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    benchmark_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    model_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("model_assets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    dataset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("dataset_assets.id", ondelete="SET NULL"), nullable=True
    )
    prompt_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("prompt_assets.id", ondelete="SET NULL"), nullable=True
    )
    benchmark_preset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("benchmark_presets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    promotion_gate: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
