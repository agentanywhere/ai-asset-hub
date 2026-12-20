"""Integration: SEED_DEMO gating (Phase 0.3)."""
from __future__ import annotations

import pytest
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.models import User
from app.models.model_asset import ModelAsset, ModelVersion
from app.seed import ensure_admin_user, seed_demo_assets


DEMO_MODEL = "finance-risk-model"


async def _purge_demo_model() -> None:
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(select(ModelAsset).where(ModelAsset.name == DEMO_MODEL))
        ).scalar_one_or_none()
        if row is None:
            return
        await db.execute(delete(ModelVersion).where(ModelVersion.model_id == row.id))
        await db.execute(delete(ModelAsset).where(ModelAsset.id == row.id))
        await db.commit()


@pytest.fixture(autouse=True)
async def _dispose_engine_after():
    yield
    await engine.dispose()


@pytest.mark.integration
async def test_seed_demo_false_path_creates_admin_and_no_demo(monkeypatch):
    """Simulate production lifespan: ensure_admin only; do not call seed_demo_assets."""
    monkeypatch.setattr(settings, "seed_demo", False)
    await _purge_demo_model()
    await ensure_admin_user()

    async with AsyncSessionLocal() as db:
        admin = (
            await db.execute(select(User).where(User.email == settings.admin_email))
        ).scalar_one_or_none()
        demo_count = (
            await db.execute(
                select(func.count()).select_from(ModelAsset).where(ModelAsset.name == DEMO_MODEL)
            )
        ).scalar_one()

    assert admin is not None
    assert demo_count == 0
    # Restore demo catalogue for sibling integration suites sharing this database.
    await seed_demo_assets()


@pytest.mark.integration
async def test_seed_demo_true_creates_demo_assets_idempotent(monkeypatch):
    monkeypatch.setattr(settings, "seed_demo", True)
    await ensure_admin_user()
    await seed_demo_assets()
    await seed_demo_assets()

    async with AsyncSessionLocal() as db:
        count = (
            await db.execute(
                select(func.count()).select_from(ModelAsset).where(ModelAsset.name == DEMO_MODEL)
            )
        ).scalar_one()
        admin = (
            await db.execute(select(User).where(User.email == settings.admin_email))
        ).scalar_one_or_none()

    assert admin is not None
    assert count == 1
