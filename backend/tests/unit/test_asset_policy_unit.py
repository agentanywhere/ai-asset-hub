"""Unit tests for organization asset policy validation (sensitivity, license, export)."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.core.asset_policy import ensure_org_policy_row, validate_asset_policy
from app.models.governance_extensions import OrganizationPolicy


@pytest.mark.asyncio
async def test_validate_asset_policy_skips_when_no_organization():
    db = AsyncMock()
    await validate_asset_policy(
        db,
        organization_id=None,
        license_value="MIT",
        data_sensitivity="public",
        export_controlled=True,
    )
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_ensure_org_policy_row_creates_defaults():
    db = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=result)
    db.flush = AsyncMock()
    db.add = MagicMock()

    row = await ensure_org_policy_row(db, "org-1")

    assert row.organization_id == "org-1"
    db.add.assert_called_once()
    db.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_ensure_org_policy_row_returns_existing():
    db = AsyncMock()
    existing = OrganizationPolicy(
        organization_id="org-x",
        allowed_sensitivity_levels=["public"],
        blocked_license_substrings=[],
        allow_export_controlled=True,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = existing
    db.execute = AsyncMock(return_value=result)

    row = await ensure_org_policy_row(db, "org-x")
    assert row is existing
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_validate_rejects_disallowed_sensitivity():
    db = AsyncMock()
    pol = OrganizationPolicy(
        organization_id="org-1",
        allowed_sensitivity_levels=["public", "internal"],
        blocked_license_substrings=[],
        allow_export_controlled=True,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = pol
    db.execute = AsyncMock(return_value=result)

    with pytest.raises(HTTPException) as ei:
        await validate_asset_policy(
            db,
            organization_id="org-1",
            license_value=None,
            data_sensitivity="restricted",
            export_controlled=False,
        )
    assert ei.value.status_code == 400
    assert "data_sensitivity" in ei.value.detail.lower() or "restricted" in ei.value.detail


@pytest.mark.asyncio
async def test_validate_rejects_blocked_license_substring():
    db = AsyncMock()
    pol = OrganizationPolicy(
        organization_id="org-1",
        allowed_sensitivity_levels=["public", "internal", "confidential", "restricted"],
        blocked_license_substrings=["gpl"],
        allow_export_controlled=True,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = pol
    db.execute = AsyncMock(return_value=result)

    with pytest.raises(HTTPException) as ei:
        await validate_asset_policy(
            db,
            organization_id="org-1",
            license_value="GNU GPLv3",
            data_sensitivity=None,
            export_controlled=False,
        )
    assert ei.value.status_code == 400
    assert "blocked" in ei.value.detail.lower() or "license" in ei.value.detail.lower()


@pytest.mark.asyncio
async def test_validate_rejects_export_when_org_disallows():
    db = AsyncMock()
    pol = OrganizationPolicy(
        organization_id="org-1",
        allowed_sensitivity_levels=["public"],
        blocked_license_substrings=[],
        allow_export_controlled=False,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = pol
    db.execute = AsyncMock(return_value=result)

    with pytest.raises(HTTPException) as ei:
        await validate_asset_policy(
            db,
            organization_id="org-1",
            license_value=None,
            data_sensitivity="public",
            export_controlled=True,
        )
    assert ei.value.status_code == 400
    assert "export" in ei.value.detail.lower()


@pytest.mark.asyncio
async def test_validate_allows_when_policy_matches():
    db = AsyncMock()
    pol = OrganizationPolicy(
        organization_id="org-1",
        allowed_sensitivity_levels=["internal"],
        blocked_license_substrings=["agpl"],
        allow_export_controlled=True,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = pol
    db.execute = AsyncMock(return_value=result)

    await validate_asset_policy(
        db,
        organization_id="org-1",
        license_value="MIT",
        data_sensitivity="internal",
        export_controlled=True,
    )
