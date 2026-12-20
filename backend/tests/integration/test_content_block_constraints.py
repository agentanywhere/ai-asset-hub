"""DB-level single-source check constraints on content blocks (Phase 1)."""
from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.database import engine


@pytest.fixture(autouse=True)
async def _dispose_engine_after():
    """IntegrityError aborts leave asyncpg connections bound to a closed loop."""
    yield
    await engine.dispose()


async def _insert_model(conn, model_id: str, name: str) -> None:
    await conn.execute(
        text(
            """
            INSERT INTO model_assets (
                id, name, tags, approval_status, export_controlled, is_public,
                created_at, updated_at
            ) VALUES (
                :id, :name, '[]'::jsonb, 'approved', false, false, NOW(), NOW()
            )
            """
        ),
        {"id": model_id, "name": name},
    )


@pytest.mark.integration
async def test_content_block_rejects_multi_source_row():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")

    model_id = str(uuid.uuid4())
    version_id = str(uuid.uuid4())
    name = f"cb-{uuid.uuid4().hex[:8]}"

    async with engine.begin() as conn:
        await _insert_model(conn, model_id, name)

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO model_versions (
                        id, model_id, version, content_kind,
                        storage_path, external_uri, created_at, updated_at
                    ) VALUES (
                        :vid, :mid, '1.0', 'uploaded',
                        'path/a', 'https://evil.example/x', NOW(), NOW()
                    )
                    """
                ),
                {"vid": version_id, "mid": model_id},
            )


@pytest.mark.integration
async def test_content_block_rejects_none_with_source():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")

    model_id = str(uuid.uuid4())
    name = f"cb2-{uuid.uuid4().hex[:8]}"

    async with engine.begin() as conn:
        await _insert_model(conn, model_id, name)

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO model_versions (
                        id, model_id, version, content_kind, storage_path,
                        created_at, updated_at
                    ) VALUES (
                        :vid, :mid, '1.0', 'none', 'still-set', NOW(), NOW()
                    )
                    """
                ),
                {"vid": str(uuid.uuid4()), "mid": model_id},
            )
