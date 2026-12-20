"""Add governed internal module hub tables.

Revision ID: 006_module_hub
Revises: 005_usage_events
Create Date: 2026-04-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "006_module_hub"
down_revision: Union[str, None] = "005_usage_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "module_assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("owner", sa.String(255), nullable=True),
        sa.Column("tags", sa.dialects.postgresql.JSONB(), nullable=True),
        sa.Column("org_scope", sa.String(128), nullable=True),
        sa.Column("project_scope", sa.String(128), nullable=True),
        sa.Column("visibility", sa.String(32), nullable=False, server_default="private"),
        sa.Column("created_by_user_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_module_assets_name", "module_assets", ["name"], unique=True)
    op.create_index("ix_module_assets_owner", "module_assets", ["owner"])
    op.create_index("ix_module_assets_org_scope", "module_assets", ["org_scope"])
    op.create_index("ix_module_assets_project_scope", "module_assets", ["project_scope"])

    op.create_table(
        "module_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("module_id", sa.String(36), sa.ForeignKey("module_assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("changelog", sa.Text(), nullable=True),
        sa.Column("compatibility", sa.dialects.postgresql.JSONB(), nullable=True),
        sa.Column("dependencies", sa.dialects.postgresql.JSONB(), nullable=True),
        sa.Column("checksum_sha256", sa.String(128), nullable=True),
        sa.Column("storage_path", sa.String(512), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("content_type", sa.String(128), nullable=True),
        sa.Column("publish_status", sa.String(32), nullable=False, server_default="pending_approval"),
        sa.Column("requested_by_user_id", sa.String(36), nullable=True),
        sa.Column("approved_by_user_id", sa.String(36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_module_versions_module_id", "module_versions", ["module_id"])
    op.create_index("ix_module_versions_version", "module_versions", ["version"])
    op.create_index("ix_module_versions_publish_status", "module_versions", ["publish_status"])
    op.create_index("ix_module_versions_requested_by_user_id", "module_versions", ["requested_by_user_id"])
    op.create_index("ix_module_versions_approved_by_user_id", "module_versions", ["approved_by_user_id"])

    op.create_table(
        "module_audit_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("module_id", sa.String(36), nullable=True),
        sa.Column("module_version_id", sa.String(36), nullable=True),
        sa.Column("actor_user_id", sa.String(36), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("details", sa.dialects.postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_module_audit_events_module_id", "module_audit_events", ["module_id"])
    op.create_index("ix_module_audit_events_module_version_id", "module_audit_events", ["module_version_id"])
    op.create_index("ix_module_audit_events_actor_user_id", "module_audit_events", ["actor_user_id"])
    op.create_index("ix_module_audit_events_action", "module_audit_events", ["action"])


def downgrade() -> None:
    op.drop_index("ix_module_audit_events_action", "module_audit_events")
    op.drop_index("ix_module_audit_events_actor_user_id", "module_audit_events")
    op.drop_index("ix_module_audit_events_module_version_id", "module_audit_events")
    op.drop_index("ix_module_audit_events_module_id", "module_audit_events")
    op.drop_table("module_audit_events")

    op.drop_index("ix_module_versions_approved_by_user_id", "module_versions")
    op.drop_index("ix_module_versions_requested_by_user_id", "module_versions")
    op.drop_index("ix_module_versions_publish_status", "module_versions")
    op.drop_index("ix_module_versions_version", "module_versions")
    op.drop_index("ix_module_versions_module_id", "module_versions")
    op.drop_table("module_versions")

    op.drop_index("ix_module_assets_project_scope", "module_assets")
    op.drop_index("ix_module_assets_org_scope", "module_assets")
    op.drop_index("ix_module_assets_owner", "module_assets")
    op.drop_index("ix_module_assets_name", "module_assets")
    op.drop_table("module_assets")

