"""
Placement + custody schema (revision 034) and settings defaults (E2).

Requires Postgres (and MinIO via the integration session fixture):

  export DATABASE_URL='postgresql+asyncpg://aihub:aihub@localhost:19432/aihub'
  # or MIGRATION_TEST_DATABASE_URL for a disposable DB

Upgrade applies to a populated database; existing version rows keep NULL placement
columns. Downgrade reverses cleanly to 033_dataset_legacy_storage_path.

This test temporarily downgrades the target database. A ``finally`` block always
returns it to ``head`` so a mid-test failure cannot poison later integration cases
on the shared cov database.
"""

from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PREV_HEAD = "033_dataset_legacy_storage_path"
THIS_REV = "034_storage_placement_custody"

_VERSION_TABLES = (
    "model_versions",
    "dataset_versions",
    "prompt_versions",
    "module_versions",
    "artifact_versions",
    "application_versions",
    "tool_versions",
)

_PLACEMENT_COLS = ("storage_backend", "storage_bucket", "storage_region")

_NEW_SETTINGS_DEFAULTS = {
    "default_storage_backend": "s3",
    "azure_blob_account_name": None,
    "azure_blob_container": None,
    "azure_blob_credential_reference": None,
    "azure_blob_customer_managed_keys_enabled": False,
    "default_custody_mode": "tiered",
    "retrieval_worker_concurrency": 1,
    "retrieval_worker_chunk_size_bytes": 8 * 1024 * 1024,
    "retrieval_worker_retry_limit": 0,
}

_NEW_SETTINGS_ENV_KEYS = (
    "DEFAULT_STORAGE_BACKEND",
    "AZURE_BLOB_ACCOUNT_NAME",
    "AZURE_BLOB_CONTAINER",
    "AZURE_BLOB_CREDENTIAL_REFERENCE",
    "AZURE_BLOB_CUSTOMER_MANAGED_KEYS_ENABLED",
    "DEFAULT_CUSTODY_MODE",
    "RETRIEVAL_WORKER_CONCURRENCY",
    "RETRIEVAL_WORKER_CHUNK_SIZE_BYTES",
    "RETRIEVAL_WORKER_RETRY_LIMIT",
)


def _sync_url(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _run_alembic(*args: str, database_url: str) -> None:
    env = {**os.environ, "DATABASE_URL": database_url}
    subprocess.run(
        ["alembic", *args],
        cwd=str(BACKEND_ROOT),
        env=env,
        check=True,
    )


def _col_exists(cur, table: str, column: str) -> bool:
    cur.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    return cur.fetchone() is not None


def _database_url() -> str | None:
    raw = os.getenv("MIGRATION_TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    return raw.strip() if raw else None


@pytest.mark.integration
def test_settings_placement_custody_defaults_without_env(monkeypatch):
    """Every new key defaults to today's behaviour when absent from the environment."""
    for key in _NEW_SETTINGS_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)

    from app.core.config import Settings
    from app.core.startup_checks import (
        collect_placeholder_secrets,
        validate_runtime_configuration,
    )

    fresh = Settings(_env_file=None)
    for name, expected in _NEW_SETTINGS_DEFAULTS.items():
        assert getattr(fresh, name) == expected, name

    # New keys must not appear in the CHANGE_ME / placeholder guard when unset.
    offenders = collect_placeholder_secrets(fresh)
    for key in _NEW_SETTINGS_ENV_KEYS:
        assert key not in offenders

    # Fresh clone / existing deploy with no new env vars still boots under debug/testing.
    fresh.testing = True
    validate_runtime_configuration(fresh)


@pytest.mark.integration
def test_migration_034_populated_upgrade_and_downgrade():
    db_url_async = _database_url()
    if not db_url_async:
        pytest.skip("Set MIGRATION_TEST_DATABASE_URL or DATABASE_URL")

    sync_url = _sync_url(db_url_async)

    try:
        import psycopg
    except ImportError:
        pytest.skip("psycopg required")

    version_id: str | None = None

    def _restore_head() -> None:
        # Always return the shared cov DB to head so a failed mid-test cannot
        # leave later integration cases on revision 033 (missing columns).
        _run_alembic("upgrade", "head", database_url=db_url_async)

    try:
        # Ensure we are at head, then step back so 034 is the only revision under test.
        _restore_head()
        _run_alembic("downgrade", PREV_HEAD, database_url=db_url_async)

        org_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        version_id = str(uuid.uuid4())
        slug = f"e2-{uuid.uuid4().hex[:8]}"
        model_name = f"e2-model-{uuid.uuid4().hex[:8]}"

        conn = psycopg.connect(sync_url)
        conn.autocommit = True
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO organizations (id, name, slug, created_at, updated_at)
                    VALUES (%s, %s, %s, NOW(), NOW())
                    """,
                    (org_id, "E2 placement org", slug),
                )
                cur.execute(
                    """
                    INSERT INTO model_assets (
                        id, name, description, organization_id, tags,
                        approval_status, export_controlled, is_public, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, '[]'::jsonb, 'approved', false, false, NOW(), NOW())
                    """,
                    (model_id, model_name, "pre-034 seed", org_id),
                )
                cur.execute(
                    """
                    INSERT INTO model_versions (
                        id, model_id, version, content_kind, lifecycle_status,
                        created_at, updated_at
                    ) VALUES (%s, %s, '1.0', 'none', 'draft', NOW(), NOW())
                    """,
                    (version_id, model_id),
                )
        finally:
            conn.close()

        _run_alembic("upgrade", THIS_REV, database_url=db_url_async)

        conn = psycopg.connect(sync_url)
        try:
            with conn.cursor() as cur:
                for table in _VERSION_TABLES:
                    for col in _PLACEMENT_COLS:
                        assert _col_exists(cur, table, col), f"{table}.{col}"
                assert _col_exists(cur, "organizations", "default_custody_mode")

                cur.execute(
                    """
                    SELECT storage_backend, storage_bucket, storage_region
                    FROM model_versions WHERE id = %s
                    """,
                    (version_id,),
                )
                row = cur.fetchone()
                assert row is not None
                assert row[0] is None and row[1] is None and row[2] is None

                cur.execute(
                    "SELECT default_custody_mode FROM organizations WHERE id = %s",
                    (org_id,),
                )
                org_row = cur.fetchone()
                assert org_row is not None
                assert org_row[0] == "tiered"
        finally:
            conn.close()

        _run_alembic("downgrade", PREV_HEAD, database_url=db_url_async)

        conn = psycopg.connect(sync_url)
        try:
            with conn.cursor() as cur:
                for table in _VERSION_TABLES:
                    for col in _PLACEMENT_COLS:
                        assert not _col_exists(cur, table, col), f"{table}.{col} still present"
                assert not _col_exists(cur, "organizations", "default_custody_mode")

                # Pre-existing row survives the round trip.
                cur.execute("SELECT id FROM model_versions WHERE id = %s", (version_id,))
                assert cur.fetchone() is not None
                cur.execute("SELECT id FROM organizations WHERE id = %s", (org_id,))
                assert cur.fetchone() is not None
        finally:
            conn.close()
    finally:
        _restore_head()

    assert version_id is not None
    conn = psycopg.connect(sync_url)
    try:
        with conn.cursor() as cur:
            assert _col_exists(cur, "model_versions", "storage_backend")
            assert _col_exists(cur, "organizations", "default_custody_mode")
            cur.execute(
                "SELECT storage_backend FROM model_versions WHERE id = %s",
                (version_id,),
            )
            assert cur.fetchone()[0] is None
    finally:
        conn.close()
