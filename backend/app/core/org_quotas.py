"""Optional Commercial quota hooks used by Community catalogue code."""
from __future__ import annotations

from app.core.commercial_plugin import get_commercial_module


def _implementation():
    return get_commercial_module("core.org_quotas")


async def ensure_catalog_quota_allows_create(db, organization_id) -> None:
    module = _implementation()
    if module:
        await module.ensure_catalog_quota_allows_create(db, organization_id)


async def ensure_project_catalog_quota_allows_create(db, organization_id, project_id) -> None:
    module = _implementation()
    if module:
        await module.ensure_project_catalog_quota_allows_create(db, organization_id, project_id)


async def ensure_project_catalog_quota_on_reassign(
    db, organization_id, new_project_id, old_project_id
) -> None:
    module = _implementation()
    if module:
        await module.ensure_project_catalog_quota_on_reassign(
            db, organization_id, new_project_id, old_project_id
        )


async def ensure_storage_headroom(db, organization_id, *, delta_bytes: int) -> None:
    module = _implementation()
    if module:
        await module.ensure_storage_headroom(db, organization_id, delta_bytes=delta_bytes)


async def sum_org_storage_bytes(db, organization_id: str) -> int:
    module = _implementation()
    if module:
        return await module.sum_org_storage_bytes(db, organization_id)
    return 0
