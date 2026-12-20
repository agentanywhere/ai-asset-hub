"""Organization policy, external catalog integrations (read-only mirrors)."""
from sqlalchemy import String, Text, ForeignKey, DateTime, func, Boolean, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import TimestampMixin, generate_uuid
from ..core.database import Base


class UserProjectMembership(Base):
    """Editor/viewer access to a project when TENANT_ISOLATION_MODE=project."""

    __tablename__ = "user_project_memberships"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    # When set, membership row is managed by SCIM/LDAP group sync for this group; cleared on reconcile.
    via_scim_group_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("scim_groups.id", ondelete="CASCADE"), nullable=True, index=True
    )


class OrganizationPolicy(Base):
    """Per-organization classification and license rules (Enterprise)."""

    __tablename__ = "organization_policies"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    allowed_sensitivity_levels: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    blocked_license_substrings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    allow_export_controlled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    catalog_requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), server_onupdate=func.now()
    )


class IntegrationSource(Base, TimestampMixin):
    """Registered external catalog (MLflow, etc.) for read-only sync."""

    __tablename__ = "integration_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # mlflow, wandb, harbor, artifactory, git_refs, huggingface, huggingface_datasets, huggingface_spaces
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    credential_env_var: Mapped[str | None] = mapped_column(String(128), nullable=True)
    extra_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    entries: Mapped[list["ExternalCatalogEntry"]] = relationship(
        "ExternalCatalogEntry", back_populates="source", cascade="all, delete-orphan"
    )


class ExternalCatalogEntry(Base):
    """Mirrored external asset row (search / compliance; not a writable ModelAsset)."""

    __tablename__ = "external_catalog_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    integration_source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("integration_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_key: Mapped[str] = mapped_column(String(512), nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    synced_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())

    source: Mapped["IntegrationSource"] = relationship("IntegrationSource", back_populates="entries")


class OrganizationMonthlyUsage(Base):
    """Rolling monthly counters for embedding and external API quotas."""

    __tablename__ = "organization_monthly_usage"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    year_month: Mapped[str] = mapped_column(String(7), primary_key=True)
    embedding_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    external_api_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CrossTenantAssetGrant(Base):
    """Explicit read grant from grantor org’s catalog row to another organization."""

    __tablename__ = "cross_tenant_asset_grants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    grantor_organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    grantee_organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(36), nullable=False)
    permission: Mapped[str] = mapped_column(String(16), nullable=False, default="read")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    granted_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LegalHold(Base):
    """Blocks automated retention deletes for an organization or a specific catalog row."""

    __tablename__ = "legal_holds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())
    released_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ResourceRetentionPolicy(Base):
    """Optional retention window per catalog kind for admin-initiated prune."""

    __tablename__ = "resource_retention_policies"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    resource_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    retention_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
