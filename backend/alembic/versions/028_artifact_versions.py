"""Create artifact_versions table with content-block and lifecycle columns.

artifact_versions carries the same content-block mixin as the other version
tables with one intentional difference: the parent FK column is artifact_id,
so there is no room for a second content-ref artifact_id.  To keep things
simple the 'artifact_ref' content_kind is excluded from the CHECK constraint
for this table (content kinds supported: none / uploaded / external_uri /
inline / endpoint).

Backfill: each artifact_assets row that has a storage_path gets a v1.0 version
record with content_kind='uploaded' and lifecycle_status='published'.

Revision ID: 028_artifact_versions
Revises:     027_archive_columns
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "028_artifact_versions"
down_revision: Union[str, None] = "027_archive_columns"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# CHECK constraint for artifact_versions — 'artifact_ref' excluded because the
# parent column already uses the name artifact_id.
_AV_SINGLE_SOURCE_CHECK = (
    "(content_kind = 'none'"
    " AND storage_path IS NULL AND external_uri IS NULL"
    " AND inline_content IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'uploaded'"
    " AND storage_path IS NOT NULL AND external_uri IS NULL"
    " AND inline_content IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'external_uri'"
    " AND external_uri IS NOT NULL AND storage_path IS NULL"
    " AND inline_content IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'inline'"
    " AND inline_content IS NOT NULL AND storage_path IS NULL"
    " AND external_uri IS NULL AND endpoint_url IS NULL)"
    " OR (content_kind = 'endpoint'"
    " AND endpoint_url IS NOT NULL AND storage_path IS NULL"
    " AND external_uri IS NULL AND inline_content IS NULL)"
)


def upgrade() -> None:
    op.create_table(
        "artifact_versions",
        # --- identity ---
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "artifact_id",
            sa.String(36),
            sa.ForeignKey("artifact_assets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # --- version metadata ---
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("changelog", sa.Text(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        # --- content block ---
        sa.Column(
            "content_kind",
            sa.String(24),
            nullable=False,
            server_default=sa.text("'none'"),
        ),
        sa.Column("storage_path", sa.String(512), nullable=True),
        sa.Column("external_uri", sa.String(2048), nullable=True),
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
        sa.CheckConstraint(
            _AV_SINGLE_SOURCE_CHECK,
            name="ck_artifact_versions_content_block_single_source",
        ),
    )

    op.create_index("ix_artifact_versions_artifact_id", "artifact_versions", ["artifact_id"])
    op.create_index("ix_artifact_versions_version", "artifact_versions", ["version"])
    op.create_index(
        "ix_artifact_versions_lifecycle_status",
        "artifact_versions",
        ["lifecycle_status"],
    )

    # Backfill: one v1.0 record per artifact_asset that already has a storage_path.
    # file_size on artifact_assets is Integer (migration 002); cast to BIGINT here.
    op.execute(sa.text(
        "INSERT INTO artifact_versions"
        "  (id, artifact_id, version, content_kind, storage_path,"
        "   file_size, content_type, lifecycle_status, created_at, updated_at)"
        " SELECT"
        "   gen_random_uuid()::text,"
        "   id,"
        "   '1.0',"
        "   'uploaded',"
        "   storage_path,"
        "   file_size::bigint,"
        "   content_type,"
        "   'published',"
        "   COALESCE(created_at, now()),"
        "   now()"
        " FROM artifact_assets"
        " WHERE storage_path IS NOT NULL"
    ))


def downgrade() -> None:
    op.drop_index("ix_artifact_versions_lifecycle_status", table_name="artifact_versions")
    op.drop_index("ix_artifact_versions_version", table_name="artifact_versions")
    op.drop_index("ix_artifact_versions_artifact_id", table_name="artifact_versions")
    op.drop_table("artifact_versions")
