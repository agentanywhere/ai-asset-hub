"""Organizations, unified audit, API key lifecycle, module tenant FK.

Revision ID: 007_enterprise
Revises: 006_module_hub
Create Date: 2026-04-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "007_enterprise"
down_revision: Union[str, None] = "006_module_hub"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    op.add_column("users", sa.Column("organization_id", sa.String(36), nullable=True))
    op.add_column("users", sa.Column("oidc_sub", sa.String(255), nullable=True))
    op.create_foreign_key(
        "fk_users_organization_id_organizations",
        "users", "organizations",
        ["organization_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_users_organization_id", "users", ["organization_id"])
    op.create_index("ix_users_oidc_sub", "users", ["oidc_sub"], unique=True)

    op.add_column("api_keys", sa.Column("key_prefix", sa.String(32), nullable=True))
    op.add_column("api_keys", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE api_keys SET key_prefix = 'ahub_unknown' WHERE key_prefix IS NULL")
    op.alter_column("api_keys", "key_prefix", nullable=False)
    op.create_index("ix_api_keys_revoked_at", "api_keys", ["revoked_at"])

    op.add_column("module_assets", sa.Column("organization_id", sa.String(36), nullable=True))
    op.create_foreign_key(
        "fk_module_assets_organization_id_organizations",
        "module_assets", "organizations",
        ["organization_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_module_assets_organization_id", "module_assets", ["organization_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("actor_user_id", sa.String(36), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_audit_events_actor_user_id", "audit_events", ["actor_user_id"])
    op.create_index("ix_audit_events_action", "audit_events", ["action"])
    op.create_index("ix_audit_events_resource_type", "audit_events", ["resource_type"])
    op.create_index("ix_audit_events_resource_id", "audit_events", ["resource_id"])
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_created_at", "audit_events")
    op.drop_table("audit_events")

    op.drop_index("ix_module_assets_organization_id", "module_assets")
    op.drop_constraint("fk_module_assets_organization_id_organizations", "module_assets", type_="foreignkey")
    op.drop_column("module_assets", "organization_id")

    op.drop_index("ix_api_keys_revoked_at", "api_keys")
    op.drop_column("api_keys", "revoked_at")
    op.drop_column("api_keys", "key_prefix")

    op.drop_index("ix_users_oidc_sub", "users")
    op.drop_index("ix_users_organization_id", "users")
    op.drop_constraint("fk_users_organization_id_organizations", "users", type_="foreignkey")
    op.drop_column("users", "oidc_sub")
    op.drop_column("users", "organization_id")

    op.drop_index("ix_organizations_slug", "organizations")
    op.drop_table("organizations")
