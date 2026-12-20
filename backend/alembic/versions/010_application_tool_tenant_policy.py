"""Tenant + classification columns on application_assets and tool_assets.

Revision ID: 010_app_tool_tenant
Revises: 009_governance
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "010_app_tool_tenant"
down_revision: Union[str, None] = "009_governance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text('ALTER TABLE application_assets DROP CONSTRAINT IF EXISTS "application_assets_name_key"'))
    op.execute(sa.text('ALTER TABLE tool_assets DROP CONSTRAINT IF EXISTS "tool_assets_name_key"'))

    op.add_column(
        "application_assets",
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("application_assets", sa.Column("data_sensitivity", sa.String(32), nullable=True))
    op.add_column(
        "application_assets",
        sa.Column("export_controlled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_application_assets_organization_id", "application_assets", ["organization_id"])
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_application_assets_org_name ON application_assets "
        "(organization_id, name) WHERE organization_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_application_assets_name_legacy ON application_assets (name) "
        "WHERE organization_id IS NULL"
    )

    op.add_column(
        "tool_assets",
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("tool_assets", sa.Column("data_sensitivity", sa.String(32), nullable=True))
    op.add_column(
        "tool_assets",
        sa.Column("export_controlled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_tool_assets_organization_id", "tool_assets", ["organization_id"])
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_tool_assets_org_name ON tool_assets "
        "(organization_id, name) WHERE organization_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_tool_assets_name_legacy ON tool_assets (name) "
        "WHERE organization_id IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_tool_assets_name_legacy")
    op.execute("DROP INDEX IF EXISTS uq_tool_assets_org_name")
    op.drop_index("ix_tool_assets_organization_id", "tool_assets")
    op.drop_column("tool_assets", "export_controlled")
    op.drop_column("tool_assets", "data_sensitivity")
    op.drop_column("tool_assets", "organization_id")

    op.execute("DROP INDEX IF EXISTS uq_application_assets_name_legacy")
    op.execute("DROP INDEX IF EXISTS uq_application_assets_org_name")
    op.drop_index("ix_application_assets_organization_id", "application_assets")
    op.drop_column("application_assets", "export_controlled")
    op.drop_column("application_assets", "data_sensitivity")
    op.drop_column("application_assets", "organization_id")

    op.create_unique_constraint("application_assets_name_key", "application_assets", ["name"])
    op.create_unique_constraint("tool_assets_name_key", "tool_assets", ["name"])
