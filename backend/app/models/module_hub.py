"""Internal module hub models: skills/modules with governed approvals."""
from datetime import datetime
from sqlalchemy import String, Text, ForeignKey, DateTime, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import TimestampMixin, generate_uuid
from .archive_mixin import ArchiveMixin
from .version_base import ContentBlockMixin, VersionLifecycleMixin
from ..core.database import Base


class ModuleAsset(Base, ArchiveMixin, TimestampMixin):
    __tablename__ = "module_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    tags: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    org_scope: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    project_scope: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    visibility: Mapped[str] = mapped_column(String(32), default="private")
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )

    versions: Mapped[list["ModuleVersion"]] = relationship(
        "ModuleVersion", back_populates="module", cascade="all, delete-orphan"
    )


class ModuleVersion(Base, ContentBlockMixin, VersionLifecycleMixin, TimestampMixin):
    __tablename__ = "module_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    module_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("module_assets.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[str] = mapped_column(String(64), index=True)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    compatibility: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    dependencies: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)

    # Existing column is Integer (not BigInteger); keep for DB alignment.
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Existing column allows longer digests than the shared mixin default.
    checksum_sha256: Mapped[str | None] = mapped_column(String(128), nullable=True)

    publish_status: Mapped[str] = mapped_column(String(32), default="pending_approval", index=True)
    requested_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    sbom_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    signature_b64: Mapped[str | None] = mapped_column(Text, nullable=True)
    signing_key_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    module: Mapped["ModuleAsset"] = relationship("ModuleAsset", back_populates="versions")


class ModuleAuditEvent(Base, TimestampMixin):
    __tablename__ = "module_audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    module_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    module_version_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
