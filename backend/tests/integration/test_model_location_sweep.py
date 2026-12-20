"""Model location sweep behaviour (Phase 1.6 / migration 030)."""
from __future__ import annotations

import json
import os
import uuid

import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.integration
async def test_model_location_sweep_preserves_metadata_and_sets_external_uri():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")

    model_id = str(uuid.uuid4())
    version_id = str(uuid.uuid4())
    name = f"sweep-{uuid.uuid4().hex[:8]}"
    original = {"model_uri": "https://registry.example/m.onnx", "keep": True}

    async with engine.begin() as conn:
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
        await conn.execute(
            text(
                """
                INSERT INTO model_versions (
                    id, model_id, version, metadata, content_kind, created_at, updated_at
                ) VALUES (
                    :vid, :mid, '1.0', CAST(:meta AS jsonb), 'none', NOW(), NOW()
                )
                """
            ),
            {"vid": version_id, "mid": model_id, "meta": json.dumps(original)},
        )
        await conn.execute(
            text(
                """
                UPDATE model_versions
                SET content_kind = 'external_uri',
                    external_uri = metadata->>'model_uri'
                WHERE id = :vid AND content_kind = 'none'
                """
            ),
            {"vid": version_id},
        )
        row = (
            await conn.execute(
                text(
                    "SELECT content_kind, external_uri, metadata FROM model_versions WHERE id = :vid"
                ),
                {"vid": version_id},
            )
        ).one()
        assert row[0] == "external_uri"
        assert row[1] == "https://registry.example/m.onnx"
        assert row[2]["keep"] is True
        assert row[2]["model_uri"] == "https://registry.example/m.onnx"
