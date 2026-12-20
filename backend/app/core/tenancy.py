"""Core tenancy facade.

Community uses unrestricted catalogue predicates. The optional Commercial
plugin supplies organisation and project isolation without becoming a core
import dependency.
"""
from __future__ import annotations

from sqlalchemy import true

from app.core.commercial_plugin import get_commercial_module


def _implementation():
    return get_commercial_module("core.tenancy")


def tenancy_organizations_predicate(user):
    module = _implementation()
    return module.tenancy_organizations_predicate(user) if module else true()


def tenancy_projects_predicate(user):
    module = _implementation()
    return module.tenancy_projects_predicate(user) if module else true()


def tenant_isolation_enabled() -> bool:
    module = _implementation()
    return module.tenant_isolation_enabled() if module else False


def tenant_admin_sees_all(user) -> bool:
    module = _implementation()
    return module.tenant_admin_sees_all(user) if module else False


def resolve_asset_organization_id(user) -> str | None:
    module = _implementation()
    return module.resolve_asset_organization_id(user) if module else None


def require_org_for_write(user) -> None:
    module = _implementation()
    if module:
        module.require_org_for_write(user)


def tenancy_match_column(org_column, user):
    module = _implementation()
    return module.tenancy_match_column(org_column, user) if module else true()


def tenancy_match_project(project_column, user):
    module = _implementation()
    return module.tenancy_match_project(project_column, user) if module else true()


def catalog_asset_scope(org_column, project_column, user):
    module = _implementation()
    return module.catalog_asset_scope(org_column, project_column, user) if module else true()


async def ensure_project_assignable(db, user, project_id, organization_id) -> None:
    module = _implementation()
    if module:
        await module.ensure_project_assignable(db, user, project_id, organization_id)
    elif project_id is not None:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="project_id requires enterprise edition",
        )
