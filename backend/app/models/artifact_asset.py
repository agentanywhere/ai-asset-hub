"""Artefacts such as model files, embeddings and checkpoints."""
from sqlalchemy import String, Text, Integer, ForeignKey, Boolean, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import TimestampMixin, generate_uuid
from .archive_mixin import ArchiveMixin
from .version_base import ContentBlockMixin, VersionLifecycleMixin
from ..core.database import Base


class ArtifactAsset(Base, ArchiveMixin, TimestampMixin):
    __tablename__ = "artifact_assets"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    tags: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    type_: Mapped[str | None] = mapped_column("type", String(64), nullable=True)
    # Denormalised pointer to the current version (maintained by the API).
    storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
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

    versions: Mapped[list["ArtifactVersion"]] = relationship(
        "ArtifactVersion", back_populates="asset", cascade="all, delete-orphan"
    )


class ArtifactVersion(Base, ContentBlockMixin, VersionLifecycleMixin, TimestampMixin):
    __tablename__ = "artifact_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    artifact_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("artifact_assets.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[str] = mapped_column(String(64), index=True)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    asset: Mapped["ArtifactAsset"] = relationship("ArtifactAsset", back_populates="versions")
