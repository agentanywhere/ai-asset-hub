"""Unit checks for catalog_access predicates (approval + cross-tenant grants)."""
from unittest.mock import MagicMock

import pytest
from sqlalchemy import and_, column, literal_column
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.elements import True_

import app.core.tenancy as tenancy_facade
from app.core import catalog_access as ca
from app.models import Role


def _compile(expr) -> str:
    return str(expr.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": False}))


def test_approval_visible_predicate_admin_is_always_true():
    user = MagicMock()
    user.role = Role.ADMIN
    st = column("approval_status")
    pred = ca.approval_visible_predicate(user, st)
    assert isinstance(pred, True_)


def test_approval_visible_predicate_viewer_restricts_to_approved_or_null():
    user = MagicMock()
    user.role = Role.VIEWER
    st = column("approval_status")
    pred = ca.approval_visible_predicate(user, st)
    sql = _compile(pred)
    assert "approval_status" in sql
    assert "IS NULL" in sql or "approved" in sql


def test_cross_tenant_grant_predicate_false_when_not_enterprise(monkeypatch):
    monkeypatch.setattr(ca, "is_enterprise", lambda: False)
    user = MagicMock()
    user.organization_id = "org-1"
    aid = column("asset_id")
    pred = ca.cross_tenant_grant_read_predicate(aid, "model", user)
    sql = _compile(pred)
    assert sql == "false"


def test_cross_tenant_grant_predicate_false_without_org(monkeypatch):
    monkeypatch.setattr(ca, "is_enterprise", lambda: True)
    user = MagicMock()
    user.organization_id = None
    aid = column("asset_id")
    pred = ca.cross_tenant_grant_read_predicate(aid, "model", user)
    assert _compile(pred) == "false"


def test_catalog_access_predicate_combines_local_and_grant(monkeypatch):
    local_tenancy = type(
        "LocalTenancy",
        (),
        {
            "catalog_asset_scope": staticmethod(
                lambda org_column, project_column, user: and_(
                    org_column == user.organization_id,
                    project_column.is_(None),
                )
            )
        },
    )
    monkeypatch.setattr(tenancy_facade, "_implementation", lambda: local_tenancy)
    monkeypatch.setattr(ca, "is_enterprise", lambda: True)

    user = MagicMock()
    user.role = Role.VIEWER
    user.organization_id = "00000000-0000-0000-0000-000000000099"

    org_col = column("organization_id")
    proj_col = column("project_id")
    asset_id_col = literal_column("'asset-id'")
    appr_col = column("approval_status")

    pred = ca.catalog_access_predicate(
        org_col,
        proj_col,
        asset_id_col,
        appr_col,
        "model",
        user,
    )
    sql = _compile(pred)
    assert "cross_tenant_asset_grants" in sql
    assert "organization_id" in sql
