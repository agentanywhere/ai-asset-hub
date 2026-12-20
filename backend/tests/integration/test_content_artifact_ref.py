"""Integration: artifact_ref attach and verify (Phase 2)."""
from __future__ import annotations

import os
import uuid
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.core.content_service import attach_artifact_ref, verify
from app.core.database import AsyncSessionLocal
from app.models import Role
from app.models.artifact_asset import ArtifactAsset
from app.models.organization import Organization


def _v(**kwargs):
    base = dict(
        id="vid",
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


@pytest.mark.integration
async def test_content_artifact_ref_link_and_missing():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")
    async with AsyncSessionLocal() as db:
        org = Organization(
            name=f"art-ref-org-{uuid.uuid4().hex[:8]}",
            slug=f"artref-{uuid.uuid4().hex[:8]}",
        )
        db.add(org)
        await db.flush()
        art = ArtifactAsset(
            name=f"weights-{uuid.uuid4().hex[:8]}",
            tags=[],
            approval_status="approved",
            export_controlled=False,
            organization_id=org.id,
        )
        db.add(art)
        await db.flush()
        user = SimpleNamespace(organization_id=org.id, id="u1", role=Role.EDITOR)
        v = _v()
        await attach_artifact_ref(db, v, art.id, user=user)
        assert v.content_kind == "artifact_ref"
        r = await verify(db, v, asset_type="model", user=user)
        assert r.ok
        with pytest.raises(LookupError):
            await attach_artifact_ref(db, _v(), str(uuid.uuid4()), user=user, replace=False)
        await db.commit()


@pytest.mark.integration
@pytest.mark.skipif(
    settings.edition != "enterprise",
    reason="Tenant isolation is supplied by the Commercial plugin",
)
async def test_content_artifact_ref_tenant_null_organization_id_denied(monkeypatch):
    """Org A must not attach or verify a foreign artefact, including null organization_id."""
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")
    from app.core.config import settings

    monkeypatch.setattr(settings, "edition", "enterprise")
    monkeypatch.setattr(settings, "tenant_isolation_mode", "organization")
    monkeypatch.setattr(settings, "tenant_admin_bypass", False)

    async with AsyncSessionLocal() as db:
        org = Organization(
            name=f"art-ref-iso-{uuid.uuid4().hex[:8]}",
            slug=f"artiso-{uuid.uuid4().hex[:8]}",
        )
        db.add(org)
        await db.flush()
        art = ArtifactAsset(
            name=f"null-org-weights-{uuid.uuid4().hex[:8]}",
            tags=[],
            approval_status="approved",
            export_controlled=False,
            organization_id=None,
        )
        db.add(art)
        await db.flush()
        foreign_id = art.id
        user_a = SimpleNamespace(organization_id=org.id, id="user-a", role=Role.EDITOR)
        try:
            await attach_artifact_ref(db, _v(), foreign_id, user=user_a)
        except LookupError:
            pass
        else:
            pytest.fail(
                f"org A attached foreign artifact {foreign_id} (organization_id=None)"
            )
        v = _v(content_kind="artifact_ref", artifact_id=foreign_id)
        r = await verify(db, v, asset_type="model", user=user_a)
        assert r.ok is False, (
            f"org A verified foreign artifact {foreign_id} (organization_id=None)"
        )
        await db.rollback()
