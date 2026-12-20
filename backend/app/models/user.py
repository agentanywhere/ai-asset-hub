"""User and API key models for role-based access control."""
from __future__ import annotations

import enum
import secrets
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, ForeignKey, Enum, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import TimestampMixin, generate_uuid
from ..core.database import Base

if TYPE_CHECKING:
    from .saved_search import SavedSearch


class Role(str, enum.Enum):
    VIEWER = "viewer"   # read-only: list, get, search, dashboard
    EDITOR = "editor"   # viewer + create/update models, datasets, prompts, versions
    ADMIN = "admin"     # editor + delete, seed, user management, API keys


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    role: Mapped[Role] = mapped_column(
        Enum(Role, values_callable=lambda x: [m.value for m in x]),
        nullable=False,
        default=Role.VIEWER,
    )
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    # Enterprise: multi-tenancy; null = not assigned (treated as global in community)
    organization_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Enterprise: OIDC subject; link account to IdP (unique when set)
    oidc_sub: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    # Enterprise: SAML NameID from IdP assertion (unique when set)
    saml_name_id: Mapped[str | None] = mapped_column(String(512), unique=True, index=True, nullable=True)
    # SCIM 2.0: IdP immutable user identifier (unique per organization_id when set)
    scim_external_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    # Last Hub role pushed via SCIM user extension / PATCH (used with group mappings for effective role).
    scim_extension_role: Mapped[str | None] = mapped_column(String(32), nullable=True)

    api_keys: Mapped[list["ApiKey"]] = relationship(
        "ApiKey", back_populates="user", cascade="all, delete-orphan"
    )
    saved_searches: Mapped[list["SavedSearch"]] = relationship(
        "SavedSearch", back_populates="user", cascade="all, delete-orphan"
    )


def generate_api_key_prefix(prefix: str = "ahub_") -> str:
    """Generate a random API key with prefix (e.g. ahub_xxxxxxxx)."""
    return prefix + secrets.token_urlsafe(32)


class ApiKey(Base, TimestampMixin):
    """Hashed API keys for programmatic access."""
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    key_hash: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )  # hash of ahub_xxxx so we never store plain key
    name: Mapped[str | None] = mapped_column(
        String(128), nullable=True
    )  # e.g. "CI job", "Notebook"
    # Non-secret display hint (first chars of the key, e.g. ahub_xxxx)
    key_prefix: Mapped[str] = mapped_column(String(32), nullable=False, default="ahub_")
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    user: Mapped["User"] = relationship("User", back_populates="api_keys")


class PasswordResetToken(Base):
    """One-time token for password reset (hashed at rest)."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    expires_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
