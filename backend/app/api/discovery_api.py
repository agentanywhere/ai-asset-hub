"""Trending, recent, featured, recommendations and natural-language assistance."""
import re
from collections import defaultdict
from datetime import datetime, timezone
from math import exp

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.catalog_access import catalog_access_predicate
from app.core.database import get_db
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.edition import require_cross_org_discovery, require_enterprise
from app.core.tenancy import catalog_asset_scope
from app.core.security import get_current_user, require_roles
from app.models import User, Role
from app.models.model_asset import ModelAsset
from app.models.dataset_asset import DatasetAsset
from app.models.prompt_asset import PromptAsset
from app.models.application_asset import ApplicationAsset
from app.models.tool_asset import ToolAsset
from app.models.artifact_asset import ArtifactAsset
from app.models.module_hub import ModuleAsset
from app.models.usage_event import UsageEvent
from app.models.prd_extensions import FeaturedPin
from app.schemas.prd_schema import DiscoveryAssistRequest, DiscoveryAssistResponse, FeaturedPinCreate, FeaturedPinRead
from app.api.search_api import SearchResultItem

router = APIRouter(
    prefix="/discovery", tags=["discovery"],
    route_class=CommitBeforeResponseRoute,
)


_ASSET_MODELS = {
    "model": ModelAsset,
    "dataset": DatasetAsset,
    "prompt": PromptAsset,
    "application": ApplicationAsset,
    "tool": ToolAsset,
    "artifact": ArtifactAsset,
    "module": ModuleAsset,
}


def _asset_visibility(asset_type: str, model, user: User):
    """Return the same read predicate used by the primary catalog routes."""
    if asset_type == "module":
        return catalog_asset_scope(model.organization_id, model.project_id, user)
    return catalog_access_predicate(
        model.organization_id,
        model.project_id,
        model.id,
        model.approval_status,
        asset_type,
        user,
        public_column=model.is_public if asset_type == "model" else None,
        archived_at_column=model.archived_at,
    )


async def _hydrate_asset(
    db: AsyncSession,
    user: User,
    asset_type: str,
    asset_id: str,
) -> SearchResultItem | None:
    """Load asset metadata only when the caller may read the catalog row."""
    model = _ASSET_MODELS.get(asset_type)
    if model is None:
        return None
    stmt = select(model).where(
        model.id == asset_id,
        _asset_visibility(asset_type, model, user),
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        return None
    return SearchResultItem(
        asset_type=asset_type,
        id=row.id,
        name=row.name,
        description=row.description,
        owner=row.owner,
        tags=row.tags or [],
    )


@router.get("/for-you", response_model=list[SearchResultItem])
async def discovery_for_you(
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Personalized feed from this user's usage_events (time-decayed); only assets visible via catalog policy."""
    stmt = (
        select(UsageEvent.asset_type, UsageEvent.asset_id, UsageEvent.created_at)
        .where(UsageEvent.user_id == user.id)
        .order_by(UsageEvent.created_at.desc())
        .limit(2500)
    )
    result = await db.execute(stmt)
    rows = result.all()
    if not rows:
        return []
    scores: dict[tuple[str, str], float] = defaultdict(float)
    now = datetime.now(timezone.utc)
    for atype, aid, ts in rows:
        ts_aware = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
        age_h = max(0.0, (now - ts_aware).total_seconds() / 3600.0)
        scores[(atype, aid)] += exp(-age_h / 200.0)
    ranked = sorted(scores.keys(), key=lambda k: -scores[k])
    out: list[SearchResultItem] = []
    for atype, aid in ranked:
        if len(out) >= limit:
            break
        item = await _hydrate_asset(db, user, atype, aid)
        if item:
            out.append(item)
    return out


@router.get("/trending", response_model=list[SearchResultItem])
async def discovery_trending(
    limit: int = Query(15, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    candidate_limit = max(50, limit * 5)
    stmt = (
        select(UsageEvent.asset_type, UsageEvent.asset_id, func.count(UsageEvent.id).label("cnt"))
        .where(UsageEvent.event_type == "view")
        .group_by(UsageEvent.asset_type, UsageEvent.asset_id)
        .order_by(func.count(UsageEvent.id).desc())
        .limit(candidate_limit)
    )
    result = await db.execute(stmt)
    out: list[SearchResultItem] = []
    for atype, aid, _ in result.all():
        if len(out) >= limit:
            break
        item = await _hydrate_asset(db, user, atype, aid)
        if item:
            out.append(item)
    return out


@router.get("/recent", response_model=list[SearchResultItem])
async def discovery_recent(
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows: list[tuple[object, SearchResultItem]] = []
    per = max(2, limit // len(_ASSET_MODELS))
    for atype, model in _ASSET_MODELS.items():
        stmt = (
            select(model)
            .where(_asset_visibility(atype, model, user))
            .order_by(model.created_at.desc())
            .limit(per)
        )
        r = await db.execute(stmt)
        for row in r.scalars().all():
            rows.append(
                (
                    row.created_at,
                    SearchResultItem(
                        asset_type=atype,
                        id=row.id,
                        name=row.name,
                        description=row.description,
                        owner=row.owner,
                        tags=row.tags or [],
                    ),
                )
            )
    rows.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in rows[:limit]]


@router.get("/featured", response_model=list[SearchResultItem])
async def discovery_featured(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    r = await db.execute(select(FeaturedPin).order_by(FeaturedPin.sort_order.asc(), FeaturedPin.created_at.asc()))
    pins = r.scalars().all()
    out: list[SearchResultItem] = []
    for p in pins:
        item = await _hydrate_asset(db, user, p.asset_type, p.asset_id)
        if item:
            out.append(item)
    return out


@router.post("/featured", response_model=FeaturedPinRead, status_code=201)
async def pin_featured(
    body: FeaturedPinCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    if await _hydrate_asset(db, current_user, body.asset_type, body.asset_id) is None:
        raise HTTPException(status_code=400, detail="Unknown asset_type / asset_id")
    ex = await db.execute(
        select(FeaturedPin).where(FeaturedPin.asset_type == body.asset_type, FeaturedPin.asset_id == body.asset_id)
    )
    if ex.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Already featured")
    pin = FeaturedPin(asset_type=body.asset_type, asset_id=body.asset_id, sort_order=body.sort_order)
    db.add(pin)
    await db.flush()
    await record_audit_event(
        db,
        action="discovery.featured.create",
        resource_type=body.asset_type,
        resource_id=body.asset_id,
        actor_user_id=current_user.id,
        details={"pin_id": str(pin.id), "sort_order": body.sort_order},
    )
    await db.refresh(pin)
    return FeaturedPinRead.model_validate(pin)


@router.delete("/featured/{pin_id}", status_code=204)
async def unpin_featured(
    pin_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    r = await db.execute(select(FeaturedPin).where(FeaturedPin.id == pin_id))
    pin = r.scalar_one_or_none()
    if not pin:
        raise HTTPException(status_code=404, detail="Pin not found")
    await db.delete(pin)
    await db.flush()
    await record_audit_event(
        db,
        action="discovery.featured.delete",
        resource_type=pin.asset_type,
        resource_id=pin.asset_id,
        actor_user_id=current_user.id,
        details={"pin_id": pin_id},
    )


@router.get("/recommendations", response_model=list[SearchResultItem])
async def discovery_recommendations(
    asset_type: str = Query(..., description="Center asset type"),
    asset_id: str = Query(..., description="Center asset id"),
    limit: int = Query(10, ge=1, le=30),
    scope: str = Query(
        "organization",
        description="organization = same-org only (Community); cross_org = Commercial",
    ),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Tag-overlap recommendations. Gated by organisational scope, not algorithm."""
    scope_norm = (scope or "organization").strip().lower()
    if scope_norm not in ("organization", "cross_org"):
        raise HTTPException(
            status_code=400,
            detail="scope must be 'organization' or 'cross_org'",
        )
    if scope_norm == "cross_org":
        require_cross_org_discovery()

    center = await _hydrate_asset(db, user, asset_type, asset_id)
    if not center:
        raise HTTPException(status_code=404, detail="Asset not found")
    tags = set(center.tags or [])
    if not tags:
        return []

    center_model = _ASSET_MODELS.get(asset_type)
    center_org_id = None
    if center_model is not None:
        crow = (
            await db.execute(select(center_model).where(center_model.id == asset_id))
        ).scalar_one_or_none()
        if crow is not None:
            center_org_id = getattr(crow, "organization_id", None)

    scored: dict[tuple[str, str], int] = defaultdict(int)
    for atype, model in _ASSET_MODELS.items():
        stmt = (
            select(model)
            .where(_asset_visibility(atype, model, user))
            .order_by(model.created_at.desc())
            .limit(200)
        )
        if scope_norm == "organization":
            # Same organisation, plus platform-public models (is_public).
            # Private assets in other orgs stay out; that is scale, not catalog access.
            if center_org_id is None:
                org_clause = model.organization_id.is_(None)
            else:
                org_clause = model.organization_id == center_org_id
            if hasattr(model, "is_public"):
                stmt = stmt.where(or_(org_clause, model.is_public.is_(True)))
            else:
                stmt = stmt.where(org_clause)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            if row.id == asset_id and atype == asset_type:
                continue
            rt = set(row.tags or [])
            overlap = len(tags & rt)
            if overlap > 0:
                scored[(atype, row.id)] = overlap
    top = sorted(scored.items(), key=lambda x: -x[1])[:limit]
    out: list[SearchResultItem] = []
    for (atype, aid), _ in top:
        item = await _hydrate_asset(db, user, atype, aid)
        if item:
            out.append(item)
    return out


_STOPWORDS = frozenset(
    "a an the to from for of in on at by with and or is are was were be been being it this that these those how what which who"
    .split()
)


@router.post("/assist", response_model=DiscoveryAssistResponse)
async def discovery_assist(
    body: DiscoveryAssistRequest,
    _: User = Depends(get_current_user),
):
    """NL assist for search query formulation — Commercial (advanced discovery)."""
    require_enterprise()
    words = [w for w in re.findall(r"[a-zA-Z0-9_]+", body.question.lower()) if w not in _STOPWORDS and len(w) > 1]
    suggested = " ".join(words[:12]) if words else body.question.strip()[:200]
    return DiscoveryAssistResponse(
        suggested_q=suggested,
        note="Use global search with suggested_q as the q parameter. Configure OPENAI for richer intent parsing.",
    )
