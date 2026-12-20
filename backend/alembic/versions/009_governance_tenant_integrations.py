"""Tenant isolation on core assets, org policy, SIEM-ready audit hooks, integrations mirror, module SBOM/signature.

Revision ID: 009_governance
Revises: 008_prd_depth
Create Date: 2026-04-27
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "009_governance"
down_revision: Union[str, None] = "008_prd_depth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Per-tenant naming: drop global unique on name, add partial uniques ---
    for table, constraint in (
        ("model_assets", "model_assets_name_key"),
        ("dataset_assets", "dataset_assets_name_key"),
        ("prompt_assets", "prompt_assets_name_key"),
    ):
        op.execute(sa.text(f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{constraint}"'))

    op.add_column(
        "model_assets",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("model_assets", sa.Column("data_sensitivity", sa.String(32), nullable=True))
    op.add_column(
        "model_assets",
        sa.Column("export_controlled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_model_assets_organization_id", "model_assets", ["organization_id"])
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_model_assets_org_name ON model_assets "
        "(organization_id, name) WHERE organization_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_model_assets_name_legacy ON model_assets (name) "
        "WHERE organization_id IS NULL"
    )

    op.add_column(
        "dataset_assets",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("dataset_assets", sa.Column("data_sensitivity", sa.String(32), nullable=True))
    op.add_column(
        "dataset_assets",
        sa.Column("export_controlled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_dataset_assets_organization_id", "dataset_assets", ["organization_id"])
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_assets_org_name ON dataset_assets "
        "(organization_id, name) WHERE organization_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_assets_name_legacy ON dataset_assets (name) "
        "WHERE organization_id IS NULL"
    )

    op.add_column(
        "prompt_assets",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("prompt_assets", sa.Column("data_sensitivity", sa.String(32), nullable=True))
    op.add_column(
        "prompt_assets",
        sa.Column("export_controlled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_prompt_assets_organization_id", "prompt_assets", ["organization_id"])
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_prompt_assets_org_name ON prompt_assets "
        "(organization_id, name) WHERE organization_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_prompt_assets_name_legacy ON prompt_assets (name) "
        "WHERE organization_id IS NULL"
    )

    op.add_column(
        "artifact_assets",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("artifact_assets", sa.Column("data_sensitivity", sa.String(32), nullable=True))
    op.add_column(
        "artifact_assets",
        sa.Column("export_controlled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_artifact_assets_organization_id", "artifact_assets", ["organization_id"])

    op.create_table(
        "organization_policies",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "allowed_sensitivity_levels",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[\"public\",\"internal\",\"confidential\",\"restricted\"]'::jsonb"),
        ),
        sa.Column(
            "blocked_license_substrings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("allow_export_controlled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "integration_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("credential_env_var", sa.String(128), nullable=True),
        sa.Column("extra_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_integration_sources_org", "integration_sources", ["organization_id"])

    op.create_table(
        "external_catalog_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "integration_source_id",
            sa.String(36),
            sa.ForeignKey("integration_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_key", sa.String(512), nullable=False),
        sa.Column("name", sa.String(512), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("uri", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_external_catalog_source", "external_catalog_entries", ["integration_source_id"])
    op.create_index(
        "ix_external_catalog_source_key",
        "external_catalog_entries",
        ["integration_source_id", "external_key"],
        unique=True,
    )

    op.add_column("module_versions", sa.Column("sbom_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("module_versions", sa.Column("signature_b64", sa.Text(), nullable=True))
    op.add_column("module_versions", sa.Column("signing_key_id", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("module_versions", "signing_key_id")
    op.drop_column("module_versions", "signature_b64")
    op.drop_column("module_versions", "sbom_json")

    op.drop_index("ix_external_catalog_source_key", "external_catalog_entries")
    op.drop_index("ix_external_catalog_source", "external_catalog_entries")
    op.drop_table("external_catalog_entries")

    op.drop_index("ix_integration_sources_org", "integration_sources")
    op.drop_table("integration_sources")

    op.drop_table("organization_policies")

    op.drop_index("ix_artifact_assets_organization_id", "artifact_assets")
    op.drop_column("artifact_assets", "export_controlled")
    op.drop_column("artifact_assets", "data_sensitivity")
    op.drop_column("artifact_assets", "organization_id")

    op.execute("DROP INDEX IF EXISTS uq_prompt_assets_name_legacy")
    op.execute("DROP INDEX IF EXISTS uq_prompt_assets_org_name")
    op.drop_index("ix_prompt_assets_organization_id", "prompt_assets")
    op.drop_column("prompt_assets", "export_controlled")
    op.drop_column("prompt_assets", "data_sensitivity")
    op.drop_column("prompt_assets", "organization_id")

    op.execute("DROP INDEX IF EXISTS uq_dataset_assets_name_legacy")
    op.execute("DROP INDEX IF EXISTS uq_dataset_assets_org_name")
    op.drop_index("ix_dataset_assets_organization_id", "dataset_assets")
    op.drop_column("dataset_assets", "export_controlled")
    op.drop_column("dataset_assets", "data_sensitivity")
    op.drop_column("dataset_assets", "organization_id")

    op.execute("DROP INDEX IF EXISTS uq_model_assets_name_legacy")
    op.execute("DROP INDEX IF EXISTS uq_model_assets_org_name")
    op.drop_index("ix_model_assets_organization_id", "model_assets")
    op.drop_column("model_assets", "export_controlled")
    op.drop_column("model_assets", "data_sensitivity")
    op.drop_column("model_assets", "organization_id")

    op.create_unique_constraint("prompt_assets_name_key", "prompt_assets", ["name"])
    op.create_unique_constraint("dataset_assets_name_key", "dataset_assets", ["name"])
    op.create_unique_constraint("model_assets_name_key", "model_assets", ["name"])
