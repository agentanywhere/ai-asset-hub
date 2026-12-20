"""Cross-tenant artifact_ref attach/verify must use catalogue access, not org-only.

A null ``organization_id`` on the target is not a free pass. Production often
runs ``tenant_isolation_mode=off``, which makes this scoping inert until
isolation is enabled; that is not a reason to skip the check.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import and_

from app.core import catalog_access as catalog_access_mod
from app.core import content_service as content_service_mod
from app.core import tenancy as tenancy_facade
from app.core.content_service import attach_artifact_ref, verify
from app.models import Role


ORG_A = "org-a-tenant-aaaaaaaaaaaaaaaa"
ORG_B = "org-b-tenant-bbbbbbbbbbbbbbbb"
FOREIGN_NULL_ORG_ARTIFACT_ID = "art-foreign-null-org-bbbbbbbbbbbb"
FOREIGN_ORG_B_ARTIFACT_ID = "art-foreign-org-b-cccccccccccccccc"


def _version(**kwargs):
    base = dict(
        id="vid-tenant",
        content_kind="none",
        storage_path=None,
        external_uri=None,
        artifact_id=None,
        inline_content=None,
        endpoint_url=None,
        checksum_sha256=None,
        checksum_verified_at=None,
        file_size=None,
        content_type=None,
        media_type=None,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def _user_org_a():
    return SimpleNamespace(id="user-a", organization_id=ORG_A, role=Role.EDITOR)


def _foreign_null_org_artifact():
    return SimpleNamespace(
        id=FOREIGN_NULL_ORG_ARTIFACT_ID,
        organization_id=None,
        project_id=None,
        archived_at=None,
        approval_status="approved",
    )


def _foreign_org_b_artifact():
    return SimpleNamespace(
        id=FOREIGN_ORG_B_ARTIFACT_ID,
        organization_id=ORG_B,
        project_id=None,
        archived_at=None,
        approval_status="approved",
    )


def _isolation_on(monkeypatch):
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
    monkeypatch.setattr(catalog_access_mod, "is_enterprise", lambda: True)


def _db_that_returns_foreign_via_get(art=None):
    """Unscoped verify falls back to db.get when the HTTP caller omits user."""
    art = art or _foreign_null_org_artifact()
    db = AsyncMock()
    db.get = AsyncMock(return_value=art)
    empty = MagicMock()
    empty.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=empty)
    return db


@pytest.mark.asyncio
async def test_org_a_cannot_attach_tenant_artifact_ref_with_null_organization_id(monkeypatch):
    _isolation_on(monkeypatch)
    user = _user_org_a()
    db = _db_that_returns_foreign_via_get()
    v = _version()

    try:
        await attach_artifact_ref(db, v, FOREIGN_NULL_ORG_ARTIFACT_ID, user=user)
    except LookupError:
        return
    pytest.fail(
        f"org A attached foreign artifact {FOREIGN_NULL_ORG_ARTIFACT_ID} "
        f"(organization_id={db.get.return_value.organization_id!r})"
    )


@pytest.mark.asyncio
async def test_org_a_cannot_verify_tenant_artifact_ref_with_null_organization_id(monkeypatch):
    _isolation_on(monkeypatch)
    user = _user_org_a()
    db = _db_that_returns_foreign_via_get()
    v = _version(
        content_kind="artifact_ref",
        artifact_id=FOREIGN_NULL_ORG_ARTIFACT_ID,
    )

    with patch.object(content_service_mod, "record_audit_event", new=AsyncMock()):
        result = await verify(db, v, user=user, asset_type="model")

    assert result.ok is False, (
        f"org A verified foreign artifact {FOREIGN_NULL_ORG_ARTIFACT_ID} "
        f"(organization_id={db.get.return_value.organization_id!r}, detail={result.detail!r})"
    )


@pytest.mark.asyncio
async def test_org_a_cannot_verify_org_b_artifact_ref_via_http_call_shape(monkeypatch):
    """content_verify must forward user so verify does not fall back to db.get.

    A user in organisation A must not verify an artifact-reference version
    pointing at an artifact owned by organisation B.
    """
    _isolation_on(monkeypatch)
    user = _user_org_a()
    db = _db_that_returns_foreign_via_get(_foreign_org_b_artifact())
    v = _version(
        content_kind="artifact_ref",
        artifact_id=FOREIGN_ORG_B_ARTIFACT_ID,
    )

    with patch.object(content_service_mod, "record_audit_event", new=AsyncMock()):
        result = await verify(
            db,
            v,
            actor_user_id=user.id,
            asset_type="model",
            asset_id="model-org-a",
            user=user,
        )

    assert result.ok is False, (
        f"org A verified foreign artifact {FOREIGN_ORG_B_ARTIFACT_ID} "
        f"(organization_id={ORG_B!r}, detail={result.detail!r})"
    )


@pytest.mark.asyncio
async def test_org_a_cannot_verify_null_org_artifact_ref_via_http_call_shape(monkeypatch):
    """Same HTTP call shape against a target whose organization_id is null."""
    _isolation_on(monkeypatch)
    user = _user_org_a()
    db = _db_that_returns_foreign_via_get()
    v = _version(
        content_kind="artifact_ref",
        artifact_id=FOREIGN_NULL_ORG_ARTIFACT_ID,
    )

    with patch.object(content_service_mod, "record_audit_event", new=AsyncMock()):
        result = await verify(
            db,
            v,
            actor_user_id=user.id,
            asset_type="model",
            asset_id="model-org-a",
            user=user,
        )

    assert result.ok is False, (
        f"org A verified foreign artifact {FOREIGN_NULL_ORG_ARTIFACT_ID} "
        f"(organization_id={db.get.return_value.organization_id!r}, detail={result.detail!r})"
    )
