"""Shared mixins for versioned asset content and lifecycle (Phase 1)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

# Re-export validators for callers that prefer the models package path.
from app.core.content_block import (  # noqa: F401
    CONTENT_KINDS,
    LIFECYCLE_STATUSES,
    LIFECYCLE_TRANSITIONS,
    validate_content_block_fields,
    validate_lifecycle_transition,
)


class ContentBlockMixin:
    """Single-source content pointer shared by all version tables."""

    content_kind: Mapped[str] = mapped_column(
        String(24), nullable=False, default="none", server_default="none"
    )
    storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    external_uri: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    artifact_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("artifact_assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    inline_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    endpoint_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    checksum_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    media_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Null means "use the deployment default" (settings.default_storage_*).
    storage_backend: Mapped[str | None] = mapped_column(String(32), nullable=True)
    storage_bucket: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Null means inherit the organisation (or deployment) custody setting.
    custody_mode: Mapped[str | None] = mapped_column(String(16), nullable=True)


class VersionLifecycleMixin:
    """Draft → published → deprecated → retired (with un-deprecate)."""

    lifecycle_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft", server_default="draft", index=True
    )
    lifecycle_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    lifecycle_changed_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
