"""Catalog row visibility: tenant scope + approval + cross-tenant read grants."""
from __future__ import annotations

from sqlalchemy import ColumnElement, and_, exists, false, func, or_, select, true

from app.core.edition import is_enterprise
from app.core.tenancy import catalog_asset_scope
from app.models import User, Role
from app.models.governance_extensions import CrossTenantAssetGrant, OrganizationPolicy


def approval_visible_predicate(user: User, status_column) -> ColumnElement:
    """Viewers only see approved catalog rows; editors/admins see all statuses."""
    if user.role in (Role.ADMIN, Role.EDITOR):
        return true()
    return or_(status_column.is_(None), status_column == "approved")


def cross_tenant_grant_read_predicate(asset_id_column, resource_type: str, user: User) -> ColumnElement:
    """Other tenants may read when an active grant targets their organization."""
    if not is_enterprise():
        return false()
    oid = user.organization_id
    if not oid:
        return false()
    return exists(
        select(CrossTenantAssetGrant.id).where(
            CrossTenantAssetGrant.grantee_organization_id == oid,
            CrossTenantAssetGrant.resource_type == resource_type,
            CrossTenantAssetGrant.resource_id == asset_id_column,
            CrossTenantAssetGrant.revoked_at.is_(None),
            or_(
                CrossTenantAssetGrant.expires_at.is_(None),
                CrossTenantAssetGrant.expires_at > func.now(),
            ),
        )
    )


def catalog_access_predicate(
    org_column,
    project_column,
    asset_id_column,
    approval_status_column,
    resource_type: str,
    user: User,
    public_column=None,
    archived_at_column=None,
    include_archived: bool = False,
) -> ColumnElement:
    """Visibility = own-tenant rows (with approval rules), OR a cross-tenant read
    grant, OR a PUBLIC/platform row.

    `public_column` (e.g. ModelAsset.is_public): when provided, rows flagged
    public are visible to every tenant — this is how the shared sovereign
    catalog ("front door") is seen by all orgs while private assets stay
    org-scoped. Public rows still respect approval visibility.

    `archived_at_column` / `include_archived`: archived rows are excluded by
    default from list, search, discovery, analytics and lineage.
    """
    local = and_(
        catalog_asset_scope(org_column, project_column, user),
        approval_visible_predicate(user, approval_status_column),
    )
    remote = cross_tenant_grant_read_predicate(asset_id_column, resource_type, user)
    if public_column is not None:
        public = and_(
            public_column.is_(True),
            approval_visible_predicate(user, approval_status_column),
        )
        visibility = or_(local, remote, public)
    else:
        visibility = or_(local, remote)

    if archived_at_column is not None and not include_archived:
        return and_(visibility, archived_at_column.is_(None))
    return visibility


async def resolve_initial_catalog_approval_status(db, organization_id: str | None) -> str:
    if not is_enterprise() or not organization_id:
        return "approved"
    pol = await db.get(OrganizationPolicy, organization_id)
    if pol and pol.catalog_requires_approval:
        return "pending"
    return "approved"
