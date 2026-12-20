"""Cross-tenant grants, API budgets, retention policies, legal holds, catalog approvals, EU risk metadata.

Revision ID: 016_governance_mt
Revises: 015_compliance_depth
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "016_governance_mt"
down_revision: Union[str, None] = "015_compliance_depth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ASSET_TABLES = (
    "model_assets",
    "dataset_assets",
    "prompt_assets",
    "artifact_assets",
    "application_assets",
    "tool_assets",
)


def upgrade() -> None:
    op.add_column("organizations", sa.Column("monthly_embedding_budget", sa.Integer(), nullable=True))
    op.add_column("organizations", sa.Column("monthly_external_api_budget", sa.Integer(), nullable=True))

    op.add_column(
        "organization_policies",
        sa.Column(
            "catalog_requires_approval",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.alter_column("organization_policies", "catalog_requires_approval", server_default=None)

    op.create_table(
        "organization_monthly_usage",
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("year_month", sa.String(length=7), nullable=False),
        sa.Column("embedding_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("external_api_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("organization_id", "year_month"),
    )

    op.create_table(
        "cross_tenant_asset_grants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("grantor_organization_id", sa.String(length=36), nullable=False),
        sa.Column("grantee_organization_id", sa.String(length=36), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("resource_id", sa.String(length=36), nullable=False),
        sa.Column("permission", sa.String(length=16), nullable=False, server_default="read"),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("granted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["grantor_organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["grantee_organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["granted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_cross_grant_grantee_res",
        "cross_tenant_asset_grants",
        ["grantee_organization_id", "resource_type", "resource_id"],
    )
    op.create_index("ix_cross_grant_grantor", "cross_tenant_asset_grants", ["grantor_organization_id"])

    op.create_table(
        "legal_holds",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=True),
        sa.Column("resource_id", sa.String(length=36), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_legal_holds_org", "legal_holds", ["organization_id", "active"])

    op.create_table(
        "resource_retention_policies",
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("organization_id", "resource_type"),
    )

    j = postgresql.JSONB()
    for t in _ASSET_TABLES:
        op.add_column(
            t,
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="approved"),
        )
        op.add_column(t, sa.Column("approval_notes", sa.Text(), nullable=True))
        op.add_column(t, sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
        op.add_column(t, sa.Column("approved_by_user_id", sa.String(length=36), nullable=True))
        op.add_column(t, sa.Column("eu_ai_act_risk_category", sa.String(length=64), nullable=True))
        op.add_column(t, sa.Column("governance_attestation", j, nullable=True))
        op.create_foreign_key(
            f"{t}_approved_by_user_id_fkey",
            t,
            "users",
            ["approved_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.alter_column(t, "approval_status", server_default=None)


def downgrade() -> None:
    for t in reversed(_ASSET_TABLES):
        op.drop_constraint(f"{t}_approved_by_user_id_fkey", t, type_="foreignkey")
        op.drop_column(t, "governance_attestation")
        op.drop_column(t, "eu_ai_act_risk_category")
        op.drop_column(t, "approved_by_user_id")
        op.drop_column(t, "approved_at")
        op.drop_column(t, "approval_notes")
        op.drop_column(t, "approval_status")

    op.drop_table("resource_retention_policies")
    op.drop_index("ix_legal_holds_org", table_name="legal_holds")
    op.drop_table("legal_holds")
    op.drop_index("ix_cross_grant_grantor", table_name="cross_tenant_asset_grants")
    op.drop_index("ix_cross_grant_grantee_res", table_name="cross_tenant_asset_grants")
    op.drop_table("cross_tenant_asset_grants")
    op.drop_table("organization_monthly_usage")
    op.drop_column("organization_policies", "catalog_requires_approval")
    op.drop_column("organizations", "monthly_external_api_budget")
    op.drop_column("organizations", "monthly_embedding_budget")
