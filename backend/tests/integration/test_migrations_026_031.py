"""
Migration path tests for 026–031 (Postgres only).

Requires a dedicated disposable database:

  export MIGRATION_TEST_DATABASE_URL='postgresql+asyncpg://aihub:aihub@localhost:9432/aihub_mig'

Or reuse the compose DB after backing up — this test upgrades/downgrades between
023_model_is_public and head.
"""

from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PHASE0_HEAD = "023_model_is_public"
PHASE1_HEAD = "031_orm_name_index_alignment"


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


def _table_exists(cur, table: str) -> bool:
    cur.execute(
        """
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = %s
        """,
        (table,),
    )
    return cur.fetchone() is not None


@pytest.mark.integration
def test_migrations_026_031_round_trip_on_populated_db():
    raw = os.getenv("MIGRATION_TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not raw:
        pytest.skip("Set MIGRATION_TEST_DATABASE_URL or DATABASE_URL")

    db_url_async = raw.strip()
    sync_url = _sync_url(db_url_async)

    try:
        import psycopg
    except ImportError:
        pytest.skip("psycopg required")

    # Ensure we are at least at Phase 0 head, then seed a model version with metadata.
    _run_alembic("upgrade", PHASE0_HEAD, database_url=db_url_async)

    org_id = str(uuid.uuid4())
    model_id = str(uuid.uuid4())
    version_id = str(uuid.uuid4())
    slug = f"p1-{uuid.uuid4().hex[:8]}"

    conn = psycopg.connect(sync_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO organizations (id, name, slug, created_at, updated_at)
                VALUES (%s, %s, %s, NOW(), NOW())
                ON CONFLICT DO NOTHING
                """,
                (org_id, "Phase1 mig org", slug),
            )
            # organizations may already exist — ignore conflicts on slug by catching
            cur.execute(
                """
                INSERT INTO model_assets (
                    id, name, description, organization_id, tags,
                    approval_status, export_controlled, is_public, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, '[]'::jsonb, 'approved', false, false, NOW(), NOW())
                ON CONFLICT DO NOTHING
                """,
                (model_id, f"p1-model-{uuid.uuid4().hex[:8]}", "seed", org_id),
            )
            cur.execute(
                """
                INSERT INTO model_versions (
                    id, model_id, version, metadata, created_at, updated_at
                ) VALUES (%s, %s, '1.0', %s::jsonb, NOW(), NOW())
                """,
                (
                    version_id,
                    model_id,
                    '{"artifact_uri": "s3://bucket/weights.bin", "note": "keep"}',
                ),
            )
    finally:
        conn.close()

    _run_alembic("upgrade", "head", database_url=db_url_async)

    conn = psycopg.connect(sync_url)
    try:
        with conn.cursor() as cur:
            assert _col_exists(cur, "model_versions", "content_kind")
            assert _col_exists(cur, "model_versions", "lifecycle_status")
            assert _col_exists(cur, "model_assets", "archived_at")
            assert _table_exists(cur, "artifact_versions")
            assert _table_exists(cur, "application_versions")
            assert _table_exists(cur, "tool_versions")
            cur.execute(
                "SELECT content_kind, external_uri, metadata FROM model_versions WHERE id = %s",
                (version_id,),
            )
            row = cur.fetchone()
            assert row is not None
            kind, uri, meta = row
            assert kind in ("external_uri", "uploaded", "none", "artifact_ref")
            assert meta.get("note") == "keep"
            assert meta.get("artifact_uri") == "s3://bucket/weights.bin"
            if kind == "external_uri":
                assert uri == "s3://bucket/weights.bin"
    finally:
        conn.close()

    _run_alembic("downgrade", PHASE0_HEAD, database_url=db_url_async)

    conn = psycopg.connect(sync_url)
    try:
        with conn.cursor() as cur:
            assert not _col_exists(cur, "model_versions", "content_kind")
            assert not _col_exists(cur, "model_assets", "archived_at")
            assert not _table_exists(cur, "artifact_versions")
            assert not _table_exists(cur, "application_versions")
            assert not _table_exists(cur, "tool_versions")
    finally:
        conn.close()

    _run_alembic("upgrade", "head", database_url=db_url_async)

    conn = psycopg.connect(sync_url)
    try:
        with conn.cursor() as cur:
            assert _col_exists(cur, "model_versions", "content_kind")
            assert _table_exists(cur, "artifact_versions")
    finally:
        conn.close()
