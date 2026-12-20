"""Optional legal-hold hook for core content deletion."""
from __future__ import annotations

from app.core.commercial_plugin import get_commercial_module


async def resource_has_active_legal_hold(
    db, organization_id: str, resource_type: str, resource_id: str
) -> bool:
    module = get_commercial_module("core.governance_retention")
    if module:
        return await module.resource_has_active_legal_hold(
            db, organization_id, resource_type, resource_id
        )
    return False
