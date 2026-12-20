"""Applications representing AI services."""
from sqlalchemy import String, Text, ForeignKey, Boolean, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import TimestampMixin, generate_uuid
from .archive_mixin import ArchiveMixin
from .version_base import ContentBlockMixin, VersionLifecycleMixin
from ..core.database import Base


class ApplicationAsset(Base, ArchiveMixin, TimestampMixin):
    __tablename__ = "application_assets"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    tags: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    task: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    framework: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    license: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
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

    versions: Mapped[list["ApplicationVersion"]] = relationship(
        "ApplicationVersion", back_populates="asset", cascade="all, delete-orphan"
    )


class ApplicationVersion(Base, ContentBlockMixin, VersionLifecycleMixin, TimestampMixin):
    __tablename__ = "application_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    application_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("application_assets.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[str] = mapped_column(String(64), index=True)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    deployment_environment: Mapped[str | None] = mapped_column(
        String(32), nullable=True, index=True
    )

    asset: Mapped["ApplicationAsset"] = relationship(
        "ApplicationAsset", back_populates="versions"
    )
