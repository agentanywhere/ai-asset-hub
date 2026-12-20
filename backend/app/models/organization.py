"""Multi-tenancy: organizations (Enterprise; optional FK on users and assets)."""
from sqlalchemy import BigInteger, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import TimestampMixin, generate_uuid
from ..core.database import Base


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    max_catalog_assets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_artifact_storage_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    kms_key_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Transparency / residency hints for compliance packs (e.g. IN, EU, US); not enforced technically here.
    data_processing_region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # India DPDP 2023: grievance officer email or ticketing URL (operator-provided).
    dpdp_grievance_contact: Mapped[str | None] = mapped_column(Text, nullable=True)
    monthly_embedding_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    monthly_external_api_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # SCIM 2.0: SHA-256 hex of bearer token (plaintext shown once when issued); scopes provisioning to this org.
    scim_bearer_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # LDAP / AD directory sync settings (bind targets, search bases, filters). Secrets via bind_password_env_var preferred.
    ldap_directory: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Custody policy: 'custody' | 'reference' | 'tiered'. Null is not used; server default is tiered.
    default_custody_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="tiered", server_default="tiered"
    )
