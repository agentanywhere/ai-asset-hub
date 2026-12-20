"""Fail fast after alembic upgrade if Postgres schema cannot match the ORM.

Catches the case where `alembic_version` was stamped at head while the database still reflects an
older `metadata.create_all()` snapshot (missing columns such as users.saml_name_id from migration
013). Fix: reset the volume — `docker compose down -v` then `docker compose up --build`.

Phase 1 also asserts content-block / archive / version tables introduced in migrations 026–031.
"""
from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text


REQUIRED_COLUMNS = {
    "users": ["saml_name_id"],
    # 026 — content block + lifecycle on the original four version tables
    "model_versions": [
        "content_kind",
        "external_uri",
        "artifact_id",
        "inline_content",
        "endpoint_url",
        "checksum_sha256",
        "checksum_verified_at",
        "file_size",
        "content_type",
        "media_type",
        "lifecycle_status",
        "lifecycle_changed_at",
        "lifecycle_changed_by",
    ],
    "dataset_versions": [
        "content_kind",
        "external_uri",
        "artifact_id",
        "inline_content",
        "endpoint_url",
        "checksum_sha256",
        "checksum_verified_at",
        "file_size",
        "content_type",
        "media_type",
        "lifecycle_status",
        "lifecycle_changed_at",
        "lifecycle_changed_by",
    ],
    "prompt_versions": [
        "content_kind",
        "storage_path",
        "external_uri",
        "artifact_id",
        "inline_content",
        "endpoint_url",
        "checksum_sha256",
        "checksum_verified_at",
        "file_size",
        "content_type",
        "media_type",
        "lifecycle_status",
        "lifecycle_changed_at",
        "lifecycle_changed_by",
    ],
    "module_versions": [
        "content_kind",
        "external_uri",
        "artifact_id",
        "inline_content",
        "endpoint_url",
        "checksum_verified_at",
        "media_type",
        "lifecycle_status",
        "lifecycle_changed_at",
        "lifecycle_changed_by",
    ],
    # 027 — archive columns on all seven asset tables
    "model_assets": ["archived_at", "archived_by_user_id", "archive_reason"],
    "dataset_assets": ["archived_at", "archived_by_user_id", "archive_reason"],
    "prompt_assets": ["archived_at", "archived_by_user_id", "archive_reason"],
    "application_assets": ["archived_at", "archived_by_user_id", "archive_reason"],
    "tool_assets": ["archived_at", "archived_by_user_id", "archive_reason"],
    "artifact_assets": ["archived_at", "archived_by_user_id", "archive_reason"],
    "module_assets": ["archived_at", "archived_by_user_id", "archive_reason"],
    # 028 / 029 — new version tables
    "artifact_versions": [
        "content_kind",
        "storage_path",
        "external_uri",
        "inline_content",
        "endpoint_url",
        "checksum_sha256",
        "lifecycle_status",
    ],
    "application_versions": [
        "content_kind",
        "storage_path",
        "external_uri",
        "artifact_id",
        "endpoint_url",
        "deployment_environment",
        "lifecycle_status",
    ],
    "tool_versions": [
        "content_kind",
        "storage_path",
        "external_uri",
        "artifact_id",
        "endpoint_url",
        "deployment_environment",
        "lifecycle_status",
    ],
}

REQUIRED_TABLES = (
    "artifact_versions",
    "application_versions",
    "tool_versions",
)

# Indexes added by 026–031 (archive indexes, lifecycle indexes, org-name uniqueness).
REQUIRED_INDEXES = (
    # 026
    "ix_model_versions_lifecycle_status",
    "ix_dataset_versions_lifecycle_status",
    "ix_prompt_versions_lifecycle_status",
    "ix_module_versions_lifecycle_status",
    "ix_model_versions_artifact_id_content",
    "ix_dataset_versions_artifact_id_content",
    "ix_prompt_versions_artifact_id_content",
    "ix_module_versions_artifact_id_content",
    # 027
    "ix_model_assets_archived_at",
    "ix_dataset_assets_archived_at",
    "ix_prompt_assets_archived_at",
    "ix_application_assets_archived_at",
    "ix_tool_assets_archived_at",
    "ix_artifact_assets_archived_at",
    "ix_module_assets_archived_at",
    # 028
    "ix_artifact_versions_artifact_id",
    "ix_artifact_versions_version",
    "ix_artifact_versions_lifecycle_status",
    # 029
    "ix_application_versions_application_id",
    "ix_application_versions_version",
    "ix_application_versions_lifecycle_status",
    "ix_tool_versions_tool_id",
    "ix_tool_versions_version",
    "ix_tool_versions_lifecycle_status",
    # 031
    "uq_model_assets_org_name",
    "uq_model_assets_name_legacy",
    "uq_dataset_assets_org_name",
    "uq_dataset_assets_name_legacy",
    "uq_prompt_assets_org_name",
    "uq_prompt_assets_name_legacy",
)

# Single-source content-block CHECKs from 026 / 028 / 029.
REQUIRED_CHECK_CONSTRAINTS = (
    "ck_model_versions_content_block_single_source",
    "ck_dataset_versions_content_block_single_source",
    "ck_prompt_versions_content_block_single_source",
    "ck_module_versions_content_block_single_source",
    "ck_artifact_versions_content_block_single_source",
    "ck_application_versions_content_block_single_source",
    "ck_tool_versions_content_block_single_source",
)


def _has_column(conn, table: str, column: str) -> bool:
    return bool(
        conn.execute(
            text(
                """
                SELECT EXISTS (
                  SELECT 1 FROM information_schema.columns
                  WHERE table_schema = 'public'
                    AND table_name = :table
                    AND column_name = :column
                )
                """
            ),
            {"table": table, "column": column},
        ).scalar()
    )


def _has_table(conn, table: str) -> bool:
    return bool(
        conn.execute(
            text(
                """
                SELECT EXISTS (
                  SELECT 1 FROM information_schema.tables
                  WHERE table_schema = 'public' AND table_name = :table
                )
                """
            ),
            {"table": table},
        ).scalar()
    )


def _has_index(conn, name: str) -> bool:
    return bool(
        conn.execute(
            text(
                """
                SELECT EXISTS (
                  SELECT 1 FROM pg_indexes
                  WHERE schemaname = 'public' AND indexname = :name
                )
                """
            ),
            {"name": name},
        ).scalar()
    )


def _has_check_constraint(conn, name: str) -> bool:
    return bool(
        conn.execute(
            text(
                """
                SELECT EXISTS (
                  SELECT 1 FROM pg_constraint
                  WHERE conname = :name AND contype = 'c'
                )
                """
            ),
            {"name": name},
        ).scalar()
    )


def main() -> int:
    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        return 0
    url = raw.replace("postgresql+asyncpg://", "postgresql+psycopg://")
    try:
        eng = create_engine(url, pool_pre_ping=True)
        with eng.connect() as conn:
            if not _has_table(conn, "users"):
                return 0

            missing: list[str] = []
            for table, columns in REQUIRED_COLUMNS.items():
                if not _has_table(conn, table):
                    missing.append(f"table:{table}")
                    continue
                for column in columns:
                    if not _has_column(conn, table, column):
                        missing.append(f"{table}.{column}")

            for table in REQUIRED_TABLES:
                if not _has_table(conn, table):
                    missing.append(f"table:{table}")

            for index in REQUIRED_INDEXES:
                if not _has_index(conn, index):
                    missing.append(f"index:{index}")

            for constraint in REQUIRED_CHECK_CONSTRAINTS:
                if not _has_check_constraint(conn, constraint):
                    missing.append(f"check:{constraint}")

            if not missing:
                print(
                    "check_schema_after_migrations: OK "
                    f"({len(REQUIRED_COLUMNS)} tables, "
                    f"{len(REQUIRED_INDEXES)} indexes, "
                    f"{len(REQUIRED_CHECK_CONSTRAINTS)} checks)"
                )
                return 0

            rev = conn.execute(
                text(
                    """
                    SELECT version_num FROM alembic_version
                    ORDER BY version_num LIMIT 1
                    """
                )
            ).scalar()

            print(
                "\n"
                "ERROR: Database schema is missing objects expected after Phase 1 migrations "
                "(026–031) or earlier releases.\n"
                f"Missing: {', '.join(missing)}\n"
                "\n"
                "Reset Postgres and re-run migrations:\n"
                "  docker compose down -v\n"
                "  docker compose up --build\n",
                file=sys.stderr,
                flush=True,
            )
            if rev:
                print(f"(alembic_version currently: {rev})", file=sys.stderr, flush=True)
            return 1
    except Exception as exc:
        print(f"check_schema_after_migrations: skipped ({exc})", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
