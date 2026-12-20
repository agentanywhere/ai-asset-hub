"""Create application_versions and tool_versions tables.

Both tables carry the full ContentBlock mixin (including an artifact_id FK for
content-ref), lifecycle columns, and a deployment_environment field.

Backfill: every existing application_assets / tool_assets row gets a v1.0
version record.  If the parent asset's metadata contains an 'endpoint' key the
version is classified as content_kind='endpoint'; otherwise 'none'.
All backfilled versions receive lifecycle_status='published'.

Revision ID: 029_application_tool_versions
Revises:     028_artifact_versions
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "029_application_tool_versions"
down_revision: Union[str, None] = "028_artifact_versions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Shared single-source CHECK (includes artifact_ref, unlike artifact_versions).
_SINGLE_SOURCE_CHECK = (
    "(content_kind = 'none'"
    " AND storage_path IS NULL AND external_uri IS NULL"
    " AND artifact_id IS NULL AND inline_content IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'uploaded'"
    " AND storage_path IS NOT NULL AND external_uri IS NULL"
    " AND artifact_id IS NULL AND inline_content IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'external_uri'"
    " AND external_uri IS NOT NULL AND storage_path IS NULL"
    " AND artifact_id IS NULL AND inline_content IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'artifact_ref'"
    " AND artifact_id IS NOT NULL AND storage_path IS NULL"
    " AND external_uri IS NULL AND inline_content IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'inline'"
    " AND inline_content IS NOT NULL AND storage_path IS NULL"
    " AND external_uri IS NULL AND artifact_id IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'endpoint'"
    " AND endpoint_url IS NOT NULL AND storage_path IS NULL"
    " AND external_uri IS NULL AND artifact_id IS NULL AND inline_content IS NULL)"
)


def _create_version_table(
    table_name: str,
    parent_fk_col: str,
    parent_fk_ref: str,
    check_name: str,
) -> None:
    op.create_table(
        table_name,
        # --- identity ---
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            parent_fk_col,
            sa.String(36),
            sa.ForeignKey(parent_fk_ref, ondelete="CASCADE"),
            nullable=False,
        ),
        # --- version metadata ---
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("changelog", sa.Text(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("deployment_environment", sa.String(32), nullable=True),
        # --- content block ---
        sa.Column(
            "content_kind",
            sa.String(24),
            nullable=False,
            server_default=sa.text("'none'"),
        ),
        sa.Column("storage_path", sa.String(512), nullable=True),
        sa.Column("external_uri", sa.String(2048), nullable=True),
        sa.Column(
            "artifact_id",
            sa.String(36),
            sa.ForeignKey("artifact_assets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("inline_content", sa.Text(), nullable=True),
        sa.Column("endpoint_url", sa.String(2048), nullable=True),
        sa.Column("checksum_sha256", sa.String(64), nullable=True),
        sa.Column("checksum_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("content_type", sa.String(128), nullable=True),
        sa.Column("media_type", sa.String(64), nullable=True),
        # --- lifecycle ---
        sa.Column(
            "lifecycle_status",
            sa.String(24),
            nullable=False,
            server_default=sa.text("'draft'"),
        ),
        sa.Column("lifecycle_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "lifecycle_changed_by",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # --- audit ---
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        # --- constraints ---
        sa.CheckConstraint(_SINGLE_SOURCE_CHECK, name=check_name),
    )

    short = table_name.replace("_versions", "")
    op.create_index(f"ix_{table_name}_{short}_id", table_name, [parent_fk_col])
    op.create_index(f"ix_{table_name}_version", table_name, ["version"])
    op.create_index(f"ix_{table_name}_lifecycle_status", table_name, ["lifecycle_status"])
    op.create_index(
        f"ix_{table_name}_artifact_id",
        table_name,
        ["artifact_id"],
        postgresql_where=sa.text("artifact_id IS NOT NULL"),
    )


def upgrade() -> None:
    _create_version_table(
        "application_versions",
        "application_id",
        "application_assets.id",
        "ck_application_versions_content_block_single_source",
    )
    _create_version_table(
        "tool_versions",
        "tool_id",
        "tool_assets.id",
        "ck_tool_versions_content_block_single_source",
    )

    # Backfill application_versions
    op.execute(sa.text(
        "INSERT INTO application_versions"
        "  (id, application_id, version, content_kind, endpoint_url,"
        "   lifecycle_status, created_at, updated_at)"
        " SELECT"
        "   gen_random_uuid()::text,"
        "   id,"
        "   '1.0',"
        "   CASE WHEN metadata->>'endpoint' IS NOT NULL THEN 'endpoint' ELSE 'none' END,"
        "   NULLIF(metadata->>'endpoint', ''),"
        "   'published',"
        "   COALESCE(created_at, now()),"
        "   now()"
        " FROM application_assets"
    ))

    # Backfill tool_versions
    op.execute(sa.text(
        "INSERT INTO tool_versions"
        "  (id, tool_id, version, content_kind, endpoint_url,"
        "   lifecycle_status, created_at, updated_at)"
        " SELECT"
        "   gen_random_uuid()::text,"
        "   id,"
        "   '1.0',"
        "   CASE WHEN metadata->>'endpoint' IS NOT NULL THEN 'endpoint' ELSE 'none' END,"
        "   NULLIF(metadata->>'endpoint', ''),"
        "   'published',"
        "   COALESCE(created_at, now()),"
        "   now()"
        " FROM tool_assets"
    ))


def downgrade() -> None:
    for tbl in ("tool_versions", "application_versions"):
        short = tbl.replace("_versions", "")
        op.drop_index(f"ix_{tbl}_artifact_id", table_name=tbl)
        op.drop_index(f"ix_{tbl}_lifecycle_status", table_name=tbl)
        op.drop_index(f"ix_{tbl}_version", table_name=tbl)
        op.drop_index(f"ix_{tbl}_{short}_id", table_name=tbl)
        op.drop_table(tbl)
