"""Add ContentBlock + Lifecycle columns to model/dataset/prompt/module versions.

Introduces a unified content-block model (content_kind, storage_path, external_uri,
artifact_id, inline_content, endpoint_url, checksum_*, media_type) and lifecycle
columns (lifecycle_status, lifecycle_changed_at, lifecycle_changed_by) to the four
main version tables.  A CHECK constraint per table enforces that exactly one
content source is populated at a time.

Backfill order (runs BEFORE check constraints are applied):
  1. prompt_versions  → content_kind='inline', inline_content=template
  2. module_versions  → content_kind='uploaded' / 'none' from storage_path
  3. dataset_versions → URI storage_path promoted to external_uri; path cleared
  4. model_versions   → content_kind='uploaded' where storage_path IS NOT NULL
     (spec says 'none', but that would violate the single-source constraint;
      storage_path rows are treated as uploaded until migration 030 sweeps them)
  5. module_versions lifecycle mapped from legacy publish_status
  6. lifecycle_status for other tables defaults to 'draft' (server default)

Revision ID: 026_content_block_lifecycle
Revises:     023_model_is_public
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "026_content_block_lifecycle"
down_revision: Union[str, None] = "023_model_is_public"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_VERSION_TABLES = ("model_versions", "dataset_versions", "prompt_versions", "module_versions")

# Check constraint expression shared across all four tables.
# Enforces that exactly one content source is active (or all are absent for 'none').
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


def _add_col(tbl: str, col: str, type_def: str) -> None:
    """ALTER TABLE … ADD COLUMN IF NOT EXISTS <col> <type_def>."""
    op.execute(sa.text(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS {col} {type_def}"))


def _add_fk(constraint: str, tbl: str, col: str, ref_tbl: str, ref_col: str = "id") -> None:
    """Add a foreign-key constraint only if it does not already exist."""
    op.execute(sa.text(
        f"DO $$ BEGIN "
        f"  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '{constraint}') THEN "
        f"    ALTER TABLE {tbl} ADD CONSTRAINT {constraint} "
        f"    FOREIGN KEY ({col}) REFERENCES {ref_tbl}({ref_col}) ON DELETE SET NULL; "
        f"  END IF; "
        f"END $$;"
    ))


def _add_check(tbl: str, constraint: str, condition: str) -> None:
    """Add a CHECK constraint only if it does not already exist."""
    op.execute(sa.text(
        f"DO $$ BEGIN "
        f"  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '{constraint}') THEN "
        f"    ALTER TABLE {tbl} ADD CONSTRAINT {constraint} CHECK ({condition}); "
        f"  END IF; "
        f"END $$;"
    ))


# ---------------------------------------------------------------------------
# Upgrade
# ---------------------------------------------------------------------------

def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. Add content-block columns to all four version tables
    # ------------------------------------------------------------------
    for tbl in _VERSION_TABLES:
        _add_col(tbl, "content_kind",         "VARCHAR(24) NOT NULL DEFAULT 'none'")
        _add_col(tbl, "external_uri",          "VARCHAR(2048)")
        _add_col(tbl, "artifact_id",           "VARCHAR(36)")
        _add_col(tbl, "inline_content",        "TEXT")
        _add_col(tbl, "endpoint_url",          "VARCHAR(2048)")
        _add_col(tbl, "checksum_verified_at",  "TIMESTAMPTZ")
        _add_col(tbl, "media_type",            "VARCHAR(64)")
        _add_col(tbl, "lifecycle_status",      "VARCHAR(24) NOT NULL DEFAULT 'draft'")
        _add_col(tbl, "lifecycle_changed_at",  "TIMESTAMPTZ")
        _add_col(tbl, "lifecycle_changed_by",  "VARCHAR(36)")

    # storage_path already exists on model_versions, dataset_versions, module_versions.
    # Add it only to prompt_versions.
    _add_col("prompt_versions", "storage_path", "VARCHAR(512)")

    # checksum_sha256 / file_size / content_type: module_versions already has these
    # (added in migration 006).  Add them to the other three.
    for tbl in ("model_versions", "dataset_versions", "prompt_versions"):
        _add_col(tbl, "checksum_sha256", "VARCHAR(64)")
        _add_col(tbl, "file_size",       "BIGINT")
        _add_col(tbl, "content_type",    "VARCHAR(128)")

    # ------------------------------------------------------------------
    # 2. Foreign-key constraints (IF NOT EXISTS via pg_constraint check)
    # ------------------------------------------------------------------
    for tbl in _VERSION_TABLES:
        _add_fk(f"fk_{tbl}_artifact_content",    tbl, "artifact_id",          "artifact_assets")
        _add_fk(f"fk_{tbl}_lifecycle_changed_by", tbl, "lifecycle_changed_by", "users")

    # ------------------------------------------------------------------
    # 3. Backfill — MUST run before check constraints are applied
    # ------------------------------------------------------------------

    # 3a. prompt_versions: all rows have template NOT NULL → inline content
    op.execute(sa.text(
        "UPDATE prompt_versions"
        " SET content_kind = 'inline',"
        "     inline_content = template"
        " WHERE template IS NOT NULL"
    ))

    # 3b. module_versions: storage_path present → uploaded, else none
    op.execute(sa.text(
        "UPDATE module_versions SET content_kind = 'uploaded' WHERE storage_path IS NOT NULL"
    ))
    # Rows with storage_path IS NULL keep the DEFAULT 'none' — no explicit update needed.

    # 3c. dataset_versions: URI-shaped storage_path → promote to external_uri and clear storage_path.
    #     The check constraint forbids both storage_path and external_uri being non-NULL,
    #     so we NULL out storage_path after copying.
    op.execute(sa.text(
        "UPDATE dataset_versions"
        " SET external_uri  = storage_path,"
        "     storage_path  = NULL,"
        "     content_kind  = 'external_uri'"
        " WHERE storage_path IS NOT NULL"
        "   AND ("
        "     storage_path ILIKE 'http%'"
        "     OR storage_path ILIKE 's3://%'"
        "     OR storage_path ILIKE 'gs://%'"
        "     OR storage_path ILIKE 'abfss://%'"
        "     OR storage_path ILIKE 'hf://%'"
        "     OR storage_path ILIKE 'mlflow://%'"
        "     OR storage_path ILIKE 'oci://%'"
        "     OR storage_path ILIKE 'file://%'"
        "   )"
    ))
    # Non-URI storage_path rows are treated as uploaded (local path).
    op.execute(sa.text(
        "UPDATE dataset_versions SET content_kind = 'uploaded'"
        " WHERE content_kind = 'none' AND storage_path IS NOT NULL"
    ))

    # 3d. model_versions: storage_path present → treat as uploaded (not 'none'),
    #     otherwise the single-source CHECK would fail for those rows.
    #     Migration 030 will later sweep metadata to discover the real content location.
    op.execute(sa.text(
        "UPDATE model_versions SET content_kind = 'uploaded'"
        " WHERE storage_path IS NOT NULL AND content_kind = 'none'"
    ))

    # 3e. module_versions: map legacy publish_status to lifecycle_status
    op.execute(sa.text(
        "UPDATE module_versions SET lifecycle_status = CASE publish_status"
        "  WHEN 'approved'         THEN 'published'"
        "  WHEN 'pending_approval' THEN 'draft'"
        "  WHEN 'rejected'         THEN 'retired'"
        "  ELSE 'draft'"
        " END"
    ))
    # lifecycle_status for model/dataset/prompt versions defaults to 'draft' via server default.

    # ------------------------------------------------------------------
    # 4. Indexes
    # ------------------------------------------------------------------
    for tbl in _VERSION_TABLES:
        op.execute(sa.text(
            f"CREATE INDEX IF NOT EXISTS ix_{tbl}_lifecycle_status ON {tbl} (lifecycle_status)"
        ))
        op.execute(sa.text(
            f"CREATE INDEX IF NOT EXISTS ix_{tbl}_artifact_id_content ON {tbl} (artifact_id)"
            f" WHERE artifact_id IS NOT NULL"
        ))

    # ------------------------------------------------------------------
    # 5. CHECK constraints — added AFTER backfill to avoid violation
    # ------------------------------------------------------------------
    for tbl in _VERSION_TABLES:
        _add_check(
            tbl,
            f"ck_{tbl}_content_block_single_source",
            _SINGLE_SOURCE_CHECK,
        )


# ---------------------------------------------------------------------------
# Downgrade
# ---------------------------------------------------------------------------

def downgrade() -> None:
    # Drop check constraints first (they reference columns we are about to drop)
    for tbl in _VERSION_TABLES:
        op.execute(sa.text(
            f"ALTER TABLE {tbl} DROP CONSTRAINT IF EXISTS"
            f" ck_{tbl}_content_block_single_source"
        ))

    # Drop partial indexes
    for tbl in _VERSION_TABLES:
        op.execute(sa.text(f"DROP INDEX IF EXISTS ix_{tbl}_lifecycle_status"))
        op.execute(sa.text(f"DROP INDEX IF EXISTS ix_{tbl}_artifact_id_content"))

    # Drop FK constraints (explicit; otherwise dropping columns may leave stale entries)
    for tbl in _VERSION_TABLES:
        op.execute(sa.text(
            f"ALTER TABLE {tbl} DROP CONSTRAINT IF EXISTS fk_{tbl}_artifact_content"
        ))
        op.execute(sa.text(
            f"ALTER TABLE {tbl} DROP CONSTRAINT IF EXISTS fk_{tbl}_lifecycle_changed_by"
        ))

    # Drop common content-block + lifecycle columns from all four tables
    _COMMON_NEW_COLS = (
        "content_kind", "external_uri", "artifact_id", "inline_content",
        "endpoint_url", "checksum_verified_at", "media_type",
        "lifecycle_status", "lifecycle_changed_at", "lifecycle_changed_by",
    )
    for tbl in _VERSION_TABLES:
        for col in _COMMON_NEW_COLS:
            op.execute(sa.text(f"ALTER TABLE {tbl} DROP COLUMN IF EXISTS {col}"))

    # storage_path was newly added only to prompt_versions
    op.execute(sa.text("ALTER TABLE prompt_versions DROP COLUMN IF EXISTS storage_path"))

    # checksum_sha256 / file_size / content_type were added only to model/dataset/prompt
    for tbl in ("model_versions", "dataset_versions", "prompt_versions"):
        for col in ("checksum_sha256", "file_size", "content_type"):
            op.execute(sa.text(f"ALTER TABLE {tbl} DROP COLUMN IF EXISTS {col}"))
