"""Demo catalogue seed must refuse production-shaped deployments.

Judgement follows ``deployment_looks_like_production`` (frontend/API public
identity), not a bypass flag. SEED_DEMO=true on a public host is the
configuration that used to plant demo assets in production.
"""
from __future__ import annotations

import pytest

from app.core.config import settings
from app.seed import seed_demo_assets, seed_demo_data


class _ShouldNotOpenDb:
    def __call__(self, *args, **kwargs):
        raise AssertionError("demo seed opened a database session")

    async def __aenter__(self):
        raise AssertionError("demo seed opened a database session")

    async def __aexit__(self, *args):
        return False


class _StopBeforeSql:
    async def __aenter__(self):
        raise RuntimeError("stop-before-sql")

    async def __aexit__(self, *args):
        return False


@pytest.mark.asyncio
async def test_seed_refused_on_production_shaped_deployment(monkeypatch, caplog):
    monkeypatch.setattr(settings, "seed_demo", True)
    monkeypatch.setattr(settings, "frontend_base_url", "https://hub.example.com")
    monkeypatch.setattr(settings, "api_public_url", "https://api.hub.example.com")
    monkeypatch.setattr("app.seed.AsyncSessionLocal", _ShouldNotOpenDb())

    with caplog.at_level("WARNING"):
        await seed_demo_assets()

    assert any("refus" in r.message.lower() for r in caplog.records), caplog.text
    assert "demo" in caplog.text.lower()


@pytest.mark.asyncio
async def test_seed_permitted_on_development_shaped_deployment(monkeypatch):
    monkeypatch.setattr(settings, "seed_demo", True)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:9000")
    monkeypatch.setattr(settings, "api_public_url", "http://127.0.0.1:9001")
    monkeypatch.setattr("app.seed.AsyncSessionLocal", lambda: _StopBeforeSql())

    with pytest.raises(RuntimeError, match="stop-before-sql"):
        await seed_demo_assets()


@pytest.mark.asyncio
async def test_seed_flag_off_existing_behaviour_unchanged_on_dev(monkeypatch):
    """seed_demo_assets does not consult SEED_DEMO; callers gate on the flag.

    Flag off must not invent a new early-return here, or POST /demo/seed breaks.
    """
    monkeypatch.setattr(settings, "seed_demo", False)
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:9000")
    monkeypatch.setattr(settings, "api_public_url", "http://localhost:9001")
    monkeypatch.setattr("app.seed.AsyncSessionLocal", lambda: _StopBeforeSql())

    with pytest.raises(RuntimeError, match="stop-before-sql"):
        await seed_demo_assets()


@pytest.mark.asyncio
async def test_seed_demo_data_refused_on_production_shaped_deployment(monkeypatch, caplog):
    monkeypatch.setattr(settings, "frontend_base_url", "https://hub.example.com")
    monkeypatch.setattr(settings, "api_public_url", "https://api.hub.example.com")

    async def _async_noop():
        return None

    monkeypatch.setattr("app.seed.ensure_admin_user", _async_noop)
    monkeypatch.setattr("app.seed.AsyncSessionLocal", _ShouldNotOpenDb())

    with caplog.at_level("WARNING"):
        await seed_demo_data()

    assert any("refus" in r.message.lower() for r in caplog.records), caplog.text
