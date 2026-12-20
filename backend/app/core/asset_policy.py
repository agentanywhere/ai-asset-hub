"""Validate data_sensitivity, license, export_controlled against OrganizationPolicy."""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.governance_extensions import OrganizationPolicy

SENSITIVITY_ORDER = ("public", "internal", "confidential", "restricted")


async def ensure_org_policy_row(db: AsyncSession, organization_id: str) -> OrganizationPolicy:
    r = await db.execute(select(OrganizationPolicy).where(OrganizationPolicy.organization_id == organization_id))
    row = r.scalar_one_or_none()
    if row:
        return row
    row = OrganizationPolicy(
        organization_id=organization_id,
        allowed_sensitivity_levels=list(SENSITIVITY_ORDER),
        blocked_license_substrings=[],
        allow_export_controlled=True,
    )
    db.add(row)
    await db.flush()
    return row


async def validate_asset_policy(
    db: AsyncSession,
    *,
    organization_id: str | None,
    license_value: str | None,
    data_sensitivity: str | None,
    export_controlled: bool,
) -> None:
    if not organization_id:
        return
    pol = await ensure_org_policy_row(db, organization_id)
    allowed = pol.allowed_sensitivity_levels or list(SENSITIVITY_ORDER)
    if data_sensitivity and data_sensitivity not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"data_sensitivity '{data_sensitivity}' is not allowed for this organization",
        )
    lic = (license_value or "").lower()
    for sub in pol.blocked_license_substrings or []:
        if sub and str(sub).lower() in lic:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="License matches a blocked pattern for this organization",
            )
    if export_controlled and not pol.allow_export_controlled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="export_controlled assets are not allowed for this organization",
        )
