"""Per-organization SSO overrides (Enterprise): OIDC issuer/client and SAML IdP metadata."""
from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import TimestampMixin
from ..core.database import Base


class OrganizationIdp(Base, TimestampMixin):
    """Optional IdP binding for a single organization (falls back to global env SSO when unset)."""

    __tablename__ = "organization_idp"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    oidc_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    oidc_issuer: Mapped[str | None] = mapped_column(Text, nullable=True)
    oidc_client_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    oidc_client_secret: Mapped[str | None] = mapped_column(Text, nullable=True)

    saml_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    saml_idp_metadata_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    saml_idp_metadata_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    saml_idp_entity_id: Mapped[str | None] = mapped_column(Text, nullable=True)
