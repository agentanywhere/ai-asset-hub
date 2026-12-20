"""
Optional migration path tests for 009 / 010 (Postgres only).

Requires a dedicated database (destructive downgrade/upgrade). Set:

  export MIGRATION_TEST_DATABASE_URL='postgresql+asyncpg://user:pass@host:5432/dbname'

The database should be disposable; the test stamps through 008, seeds rows, upgrades
through 009 and 010, then returns to head.
"""

from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]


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


@pytest.mark.integration
def test_migrations_009_and_010_upgrade_with_legacy_seed():
    raw = os.getenv("MIGRATION_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Set MIGRATION_TEST_DATABASE_URL to run migration upgrade tests")

    db_url_async = raw.strip()
    sync_url = _sync_url(db_url_async)

    try:
        import psycopg
    except ImportError:
        pytest.skip("psycopg required for migration DB introspection")

    # Disposable DB may already be at head from a sibling migration test.
    # Reset to empty, then climb to 008 before seeding legacy rows.
    try:
        _run_alembic("downgrade", "base", database_url=db_url_async)
    except subprocess.CalledProcessError:
        pass
    _run_alembic("upgrade", "008_prd_depth", database_url=db_url_async)

    org_id = str(uuid.uuid4())
    model_id = str(uuid.uuid4())
    app_id = str(uuid.uuid4())
    slug = f"mig-{uuid.uuid4().hex[:10]}"

    conn = psycopg.connect(sync_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO organizations (id, name, slug, created_at, updated_at)
                VALUES (%s, %s, %s, NOW(), NOW())
                """,
                (org_id, "Migration seed org", slug),
            )
            cur.execute(
                """
                INSERT INTO model_assets (
                    id, name, description, owner, license, tags, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s::jsonb, NOW(), NOW())
                """,
                (model_id, f"mig-model-{uuid.uuid4().hex[:8]}", "seed", "owner", None, "[]"),
            )
            cur.execute(
                """
                INSERT INTO application_assets (
                    id, name, description, owner, tags, metadata, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, NOW(), NOW())
                """,
                (app_id, f"mig-app-{uuid.uuid4().hex[:8]}", "seed", "owner", "[]", "{}"),
            )
    finally:
        conn.close()

    _run_alembic("upgrade", "009_governance", database_url=db_url_async)

    conn = psycopg.connect(sync_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'model_assets'
                  AND column_name = 'organization_id'
                """
            )
            assert cur.fetchone() is not None
            cur.execute(
                "UPDATE model_assets SET organization_id = %s WHERE id = %s",
                (org_id, model_id),
            )
            cur.execute("SELECT COUNT(*) FROM organization_policies WHERE organization_id = %s", (org_id,))
            assert cur.fetchone()[0] == 0
    finally:
        conn.close()

    _run_alembic("upgrade", "010_app_tool_tenant", database_url=db_url_async)

    conn = psycopg.connect(sync_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'application_assets'
                  AND column_name = 'organization_id'
                """
            )
            assert cur.fetchone() is not None
            cur.execute(
                "UPDATE application_assets SET organization_id = %s WHERE id = %s",
                (org_id, app_id),
            )
    finally:
        conn.close()

    _run_alembic("upgrade", "head", database_url=db_url_async)
