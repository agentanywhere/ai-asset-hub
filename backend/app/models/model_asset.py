"""Model registry - LLMs, embeddings, fine-tuned models."""
from sqlalchemy import String, Text, ForeignKey, Boolean, DateTime, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import TimestampMixin, generate_uuid
from .archive_mixin import ArchiveMixin
from .version_base import ContentBlockMixin, VersionLifecycleMixin
from ..core.database import Base


class ModelAsset(Base, ArchiveMixin, TimestampMixin):
    __tablename__ = "model_assets"
    __table_args__ = (
        Index(
            "uq_model_assets_org_name",
            "organization_id",
            "name",
            unique=True,
            postgresql_where="organization_id IS NOT NULL",
        ),
        Index(
            "uq_model_assets_name_legacy",
            "name",
            unique=True,
            postgresql_where="organization_id IS NULL",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    # Uniqueness is org-scoped via partial indexes (migration 009 / 031), not global.
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    license: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tags: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    model_card: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    data_sensitivity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    export_controlled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), default="approved", nullable=False)
    approval_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    eu_ai_act_risk_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    governance_attestation: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    jurisdiction: Mapped[str | None] = mapped_column(String(2), nullable=True, index=True)
    data_residency_region: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sovereignty_class: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)

    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    versions: Mapped[list["ModelVersion"]] = relationship(
        "ModelVersion", back_populates="asset", cascade="all, delete-orphan"
    )


class ModelVersion(Base, ContentBlockMixin, VersionLifecycleMixin, TimestampMixin):
    __tablename__ = "model_versions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    model_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("model_assets.id", ondelete="CASCADE")
    )
    version: Mapped[str] = mapped_column(String(64), index=True)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    framework: Mapped[str | None] = mapped_column(String(64), nullable=True)
    task: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    asset: Mapped["ModelAsset"] = relationship("ModelAsset", back_populates="versions")
