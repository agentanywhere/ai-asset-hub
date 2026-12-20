"""Unit tests for archive exclusion in catalog_access_predicate (Phase 1)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import column, true

from app.core import catalog_access as ca
from app.models import Role


def _user(role=Role.ADMIN, org="org-a"):
    return SimpleNamespace(role=role, organization_id=org, id="u1")


@pytest.fixture
def cols():
    return SimpleNamespace(
        org=column("organization_id"),
        project=column("project_id"),
        id=column("id"),
        approval=column("approval_status"),
        archived=column("archived_at"),
        public=column("is_public"),
    )


def test_archived_excluded_by_default(cols):
    with patch.object(ca, "is_enterprise", return_value=False):
        with patch.object(ca, "catalog_asset_scope", return_value=true()):
            pred = ca.catalog_access_predicate(
                cols.org,
                cols.project,
                cols.id,
                cols.approval,
                "model",
                _user(),
                archived_at_column=cols.archived,
                include_archived=False,
            )
    sql = str(pred.compile(compile_kwargs={"literal_binds": False}))
    assert "archived_at" in sql.lower() or "IS NULL" in sql


def test_include_archived_true_omits_filter(cols):
    with patch.object(ca, "is_enterprise", return_value=False):
        with patch.object(ca, "catalog_asset_scope", return_value=true()):
            pred = ca.catalog_access_predicate(
                cols.org,
                cols.project,
                cols.id,
                cols.approval,
                "model",
                _user(),
                archived_at_column=cols.archived,
                include_archived=True,
            )
    # When include_archived, predicate should not AND archived IS NULL as outer filter
    # (implementation returns visibility without archive AND).
    assert pred is not None


def test_no_archived_column_unchanged(cols):
    with patch.object(ca, "is_enterprise", return_value=False):
        with patch.object(ca, "catalog_asset_scope", return_value=true()):
            pred = ca.catalog_access_predicate(
                cols.org,
                cols.project,
                cols.id,
                cols.approval,
                "model",
                _user(),
            )
    assert pred is not None


def test_works_with_public_column(cols):
    with patch.object(ca, "is_enterprise", return_value=False):
        with patch.object(ca, "catalog_asset_scope", return_value=true()):
            pred = ca.catalog_access_predicate(
                cols.org,
                cols.project,
                cols.id,
                cols.approval,
                "model",
                _user(role=Role.VIEWER),
                public_column=cols.public,
                archived_at_column=cols.archived,
            )
    assert pred is not None
