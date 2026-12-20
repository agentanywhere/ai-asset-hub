"""Cross-tenant same-name collision after migration 031 (Phase 1)."""
from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, engine
from app.models import ModelAsset, DatasetAsset, PromptAsset, Organization


@pytest.fixture(autouse=True)
async def _dispose_engine_after():
    """IntegrityError aborts leave asyncpg connections bound to a closed loop."""
    yield
    await engine.dispose()


@pytest.mark.integration
async def test_two_orgs_may_register_same_model_dataset_prompt_names():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")

    shared = f"shared-name-{uuid.uuid4().hex[:8]}"
    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())

    async with AsyncSessionLocal() as db:
        db.add(
            Organization(
                id=org_a,
                name=f"Org A {org_a[:8]}",
                slug=f"org-a-{org_a[:8]}",
            )
        )
        db.add(
            Organization(
                id=org_b,
                name=f"Org B {org_b[:8]}",
                slug=f"org-b-{org_b[:8]}",
            )
        )
        await db.flush()
        for org in (org_a, org_b):
            db.add(
                ModelAsset(
                    name=shared,
                    organization_id=org,
                    tags=[],
                    approval_status="approved",
                    export_controlled=False,
                    is_public=False,
                )
            )
            db.add(
                DatasetAsset(
                    name=shared,
                    organization_id=org,
                    tags=[],
                    approval_status="approved",
                    export_controlled=False,
                )
            )
            db.add(
                PromptAsset(
                    name=shared,
                    organization_id=org,
                    tags=[],
                    approval_status="approved",
                    export_controlled=False,
                )
            )
        await db.commit()

    async with AsyncSessionLocal() as db:
        models = (
            await db.execute(select(ModelAsset).where(ModelAsset.name == shared))
        ).scalars().all()
        datasets = (
            await db.execute(select(DatasetAsset).where(DatasetAsset.name == shared))
        ).scalars().all()
        prompts = (
            await db.execute(select(PromptAsset).where(PromptAsset.name == shared))
        ).scalars().all()

    assert len(models) == 2
    assert len(datasets) == 2
    assert len(prompts) == 2
    assert {m.organization_id for m in models} == {org_a, org_b}


@pytest.mark.integration
async def test_same_org_duplicate_model_name_still_refused():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")

    org = str(uuid.uuid4())
    name = f"dup-{uuid.uuid4().hex[:8]}"

    async with engine.begin() as conn:
        await conn.execute(
            text(
                """
                INSERT INTO organizations (id, name, slug, created_at, updated_at)
                VALUES (:id, :name, :slug, NOW(), NOW())
                """
            ),
            {"id": org, "name": f"Org {org[:8]}", "slug": f"org-{org[:8]}"},
        )
        await conn.execute(
            text(
                """
                INSERT INTO model_assets (
                    id, name, organization_id, tags, approval_status,
                    export_controlled, is_public, created_at, updated_at
                ) VALUES (
                    :id, :name, :org, '[]'::jsonb, 'approved', false, false, NOW(), NOW()
                )
                """
            ),
            {"id": str(uuid.uuid4()), "name": name, "org": org},
        )

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO model_assets (
                        id, name, organization_id, tags, approval_status,
                        export_controlled, is_public, created_at, updated_at
                    ) VALUES (
                        :id, :name, :org, '[]'::jsonb, 'approved', false, false, NOW(), NOW()
                    )
                    """
                ),
                {"id": str(uuid.uuid4()), "name": name, "org": org},
            )
