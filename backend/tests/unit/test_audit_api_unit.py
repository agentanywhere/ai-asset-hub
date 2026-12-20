"""Community unit tests for audit API query and list behaviour."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api import audit_api as core_audit_api_mod
from app.api.audit_api import _fetch_audit_events, list_audit_events


@pytest.mark.asyncio
async def test_fetch_audit_events_used_by_list(monkeypatch):
    ev = SimpleNamespace(
        id="e1",
        created_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
        action="login",
        resource_type="user",
        resource_id="u1",
        actor_user_id="u1",
        details={},
    )

    async def fake_fetch(db, **kwargs):
        assert kwargs["action"] == "login"
        assert kwargs["limit"] == 10
        return [ev]

    monkeypatch.setattr(core_audit_api_mod, "_fetch_audit_events", fake_fetch)
    db = AsyncMock()
    admin = MagicMock()
    rows = await list_audit_events(
        action="login",
        resource_type=None,
        actor_user_id=None,
        since=None,
        until=None,
        limit=10,
        db=db,
        _=admin,
    )
    assert len(rows) == 1
    assert rows[0].action == "login"

@pytest.mark.asyncio
async def test_fetch_audit_events_query_execution():
    ev = SimpleNamespace()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [ev]
    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)

    rows = await _fetch_audit_events(
        db,
        action="patch",
        resource_type="model",
        actor_user_id="u1",
        since=datetime(2026, 1, 1, tzinfo=timezone.utc),
        until=datetime(2026, 6, 1, tzinfo=timezone.utc),
        limit=99,
    )
    assert rows == [ev]
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_fetch_audit_events_filters(monkeypatch):
    captured = {}

    async def spy_fetch(db, **kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(core_audit_api_mod, "_fetch_audit_events", spy_fetch)
    since = datetime(2026, 1, 1, tzinfo=timezone.utc)
    until = datetime(2026, 12, 31, tzinfo=timezone.utc)
    await list_audit_events(
        action="a",
        resource_type="model",
        actor_user_id="actor-1",
        since=since,
        until=until,
        limit=25,
        db=AsyncMock(),
        _=MagicMock(),
    )
    assert captured["action"] == "a"
    assert captured["resource_type"] == "model"
    assert captured["actor_user_id"] == "actor-1"
    assert captured["since"] == since
    assert captured["until"] == until
    assert captured["limit"] == 25
