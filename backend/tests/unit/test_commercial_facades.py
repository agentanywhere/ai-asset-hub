"""Core facades remain safe without the optional Commercial package."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.core import governance_retention, tenancy


@pytest.mark.asyncio
async def test_tenancy_facade_delegates_every_operation(monkeypatch) -> None:
    implementation = SimpleNamespace(
        tenancy_organizations_predicate=MagicMock(return_value="organizations"),
        tenancy_projects_predicate=MagicMock(return_value="projects"),
        tenant_isolation_enabled=MagicMock(return_value=True),
        tenant_admin_sees_all=MagicMock(return_value=True),
        resolve_asset_organization_id=MagicMock(return_value="org-1"),
        require_org_for_write=MagicMock(),
        tenancy_match_column=MagicMock(return_value="organization-match"),
        tenancy_match_project=MagicMock(return_value="project-match"),
        catalog_asset_scope=MagicMock(return_value="catalog-scope"),
        ensure_project_assignable=AsyncMock(),
    )
    monkeypatch.setattr(tenancy, "_implementation", lambda: implementation)
    user = MagicMock()
    column = MagicMock()

    assert tenancy.tenancy_organizations_predicate(user) == "organizations"
    assert tenancy.tenancy_projects_predicate(user) == "projects"
    assert tenancy.tenant_isolation_enabled() is True
    assert tenancy.tenant_admin_sees_all(user) is True
    assert tenancy.resolve_asset_organization_id(user) == "org-1"
    tenancy.require_org_for_write(user)
    assert tenancy.tenancy_match_column(column, user) == "organization-match"
    assert tenancy.tenancy_match_project(column, user) == "project-match"
    assert tenancy.catalog_asset_scope(column, column, user) == "catalog-scope"
    await tenancy.ensure_project_assignable("db", user, "project-1", "org-1")

    implementation.require_org_for_write.assert_called_once_with(user)
    implementation.ensure_project_assignable.assert_awaited_once()


@pytest.mark.asyncio
async def test_tenancy_facade_community_fallbacks(monkeypatch) -> None:
    monkeypatch.setattr(tenancy, "_implementation", lambda: None)
    user = MagicMock()
    column = MagicMock()

    tenancy.tenancy_organizations_predicate(user)
    tenancy.tenancy_projects_predicate(user)
    assert tenancy.tenant_isolation_enabled() is False
    assert tenancy.tenant_admin_sees_all(user) is False
    assert tenancy.resolve_asset_organization_id(user) is None
    tenancy.require_org_for_write(user)
    tenancy.tenancy_match_column(column, user)
    tenancy.tenancy_match_project(column, user)
    tenancy.catalog_asset_scope(column, column, user)
    await tenancy.ensure_project_assignable("db", user, None, None)

    with pytest.raises(HTTPException) as exc:
        await tenancy.ensure_project_assignable("db", user, "project-1", None)
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_governance_retention_facade_present_and_absent(monkeypatch) -> None:
    implementation = SimpleNamespace(
        resource_has_active_legal_hold=AsyncMock(return_value=True)
    )
    monkeypatch.setattr(
        governance_retention,
        "get_commercial_module",
        lambda _: implementation,
    )
    assert await governance_retention.resource_has_active_legal_hold(
        "db", "org-1", "model", "asset-1"
    )

    monkeypatch.setattr(
        governance_retention,
        "get_commercial_module",
        lambda _: None,
    )
    assert not await governance_retention.resource_has_active_legal_hold(
        "db", "org-1", "model", "asset-1"
    )
