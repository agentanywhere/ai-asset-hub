"""Integration: purge blocked by legal hold (Phase 2)."""
from __future__ import annotations

import os
import uuid

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.content_service import assert_purge_allowed
from app.core.database import AsyncSessionLocal
from app.models.governance_extensions import LegalHold
from app.models.organization import Organization


@pytest.mark.integration
@pytest.mark.skipif(
    settings.edition != "enterprise",
    reason="Legal holds are supplied by the Commercial plugin",
)
async def test_content_purge_refused_under_legal_hold():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")
    org_id = str(uuid.uuid4())
    resource_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        db.add(
            Organization(
                id=org_id,
                name=f"Hold org {org_id[:8]}",
                slug=f"hold-{org_id[:8]}",
            )
        )
        await db.flush()
        db.add(
            LegalHold(
                organization_id=org_id,
                scope_type="resource",
                resource_type="model",
                resource_id=resource_id,
                reason="litigation",
                active=True,
            )
        )
        await db.commit()
        with pytest.raises(HTTPException) as ei:
            await assert_purge_allowed(
                db,
                organization_id=org_id,
                resource_type="model",
                resource_id=resource_id,
            )
        assert ei.value.status_code == 409
        detail = ei.value.detail
        assert isinstance(detail, dict)
        assert detail.get("code") == "governance.legal_hold"
