"""Usage analytics API for proof points, org dashboards, and retention views."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.edition import require_enterprise
from app.core.org_quotas import sum_org_storage_bytes
from app.core.security import get_current_user, require_roles
from app.core.tenancy import tenant_admin_sees_all
from app.models import User, Role
from app.models.organization import Organization
from app.models.prd_extensions import EvaluationRun, ExperimentRun
from app.models.usage_event import UsageEvent

router = APIRouter(
    prefix="/analytics", tags=["analytics"],
    route_class=CommitBeforeResponseRoute,
)


def _resolve_org_scope(user: User, organization_id: str | None) -> str | None:
    """
    None = platform-wide (admin with bypass only).
    str = filter to that organization.
    """
    require_enterprise()
    if user.role == Role.ADMIN and tenant_admin_sees_all(user):
        return organization_id
    oid = user.organization_id
    if not oid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization context required",
        )
    if organization_id and organization_id != oid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    return oid


def _usage_org_filter(stmt, oid: str | None):
    if oid:
        return stmt.where(UsageEvent.organization_id == oid)
    return stmt


@router.get("/events")
async def usage_event_counts(
    event_type: str | None = Query(None, description="Filter by event_type: view/download"),
    db: AsyncSession = Depends(get_db),
    _: User = require_roles(Role.ADMIN),
):
    stmt = select(UsageEvent.event_type, func.count(UsageEvent.id)).group_by(UsageEvent.event_type)
    if event_type:
        stmt = stmt.where(UsageEvent.event_type == event_type)
    result = await db.execute(stmt)
    return [{"event_type": t, "count": int(c or 0)} for t, c in result.all()]


@router.get("/top-assets")
async def top_assets(
    event_type: str = Query("view", description="view or download"),
    limit: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = require_roles(Role.ADMIN),
):
    stmt = (
        select(UsageEvent.asset_type, UsageEvent.asset_id, func.count(UsageEvent.id).label("count"))
        .where(UsageEvent.event_type == event_type)
        .group_by(UsageEvent.asset_type, UsageEvent.asset_id)
        .order_by(func.count(UsageEvent.id).desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    return [
        {"asset_type": t, "asset_id": aid, "count": int(cnt or 0)}
        for t, aid, cnt in result.all()
    ]


async def _event_totals(db: AsyncSession, oid: str | None) -> list[dict]:
    stmt = select(UsageEvent.event_type, func.count(UsageEvent.id)).group_by(UsageEvent.event_type)
    stmt = _usage_org_filter(stmt, oid)
    result = await db.execute(stmt)
    return [{"event_type": t, "count": int(c or 0)} for t, c in result.all()]


async def _top_for_org(
    db: AsyncSession, oid: str | None, event_type: str, limit: int
) -> list[dict]:
    stmt = (
        select(UsageEvent.asset_type, UsageEvent.asset_id, func.count(UsageEvent.id).label("count"))
        .where(UsageEvent.event_type == event_type)
        .group_by(UsageEvent.asset_type, UsageEvent.asset_id)
        .order_by(func.count(UsageEvent.id).desc())
        .limit(limit)
    )
    stmt = _usage_org_filter(stmt, oid)
    result = await db.execute(stmt)
    return [
        {"asset_type": t, "asset_id": aid, "count": int(cnt or 0)}
        for t, aid, cnt in result.all()
    ]


async def _artifact_module_storage_bytes(db: AsyncSession, oid: str | None) -> int:
    """Artifact file_size + module package bytes for org(s)."""
    if oid:
        return await sum_org_storage_bytes(db, oid)
    total = 0
    org_ids = (await db.execute(select(Organization.id))).scalars().all()
    for org_id in org_ids:
        total += await sum_org_storage_bytes(db, org_id)
    return total


async def _usage_events_since_interval(db: AsyncSession, oid: str | None, interval_sql: str) -> int:
    now = func.now()
    stmt = select(func.count()).select_from(UsageEvent).where(UsageEvent.created_at >= now - text(interval_sql))
    stmt = _usage_org_filter(stmt, oid)
    r = await db.execute(stmt)
    return int(r.scalar() or 0)


async def _top_users_by_usage(db: AsyncSession, oid: str | None, limit: int) -> list[dict]:
    stmt = (
        select(UsageEvent.user_id, func.count(UsageEvent.id).label("cnt"))
        .where(UsageEvent.user_id.isnot(None))
        .group_by(UsageEvent.user_id)
        .order_by(func.count(UsageEvent.id).desc())
        .limit(limit)
    )
    stmt = _usage_org_filter(stmt, oid)
    result = await db.execute(stmt)
    return [{"user_id": uid, "count": int(c or 0)} for uid, c in result.all()]


async def _retention_buckets(db: AsyncSession, oid: str | None) -> list[dict]:
    """Non-overlapping age buckets for catalog usage events (UTC)."""
    now = func.now()

    async def bucket(where_clause) -> int:
        stmt = select(func.count()).select_from(UsageEvent).where(where_clause)
        stmt = _usage_org_filter(stmt, oid)
        r = await db.execute(stmt)
        return int(r.scalar() or 0)

    b7 = await bucket(UsageEvent.created_at >= now - text("interval '7 days'"))
    b30 = await bucket(
        (UsageEvent.created_at < now - text("interval '7 days'"))
        & (UsageEvent.created_at >= now - text("interval '30 days'"))
    )
    b90 = await bucket(
        (UsageEvent.created_at < now - text("interval '30 days'"))
        & (UsageEvent.created_at >= now - text("interval '90 days'"))
    )
    bold = await bucket(UsageEvent.created_at < now - text("interval '90 days'"))
    return [
        {"bucket": "0-7d", "count": b7},
        {"bucket": "8-30d", "count": b30},
        {"bucket": "31-90d", "count": b90},
        {"bucket": "90d+", "count": bold},
    ]


@router.get("/org-dashboard")
async def org_dashboard(
    organization_id: str | None = Query(
        None,
        description="Admin (with bypass): restrict to one org. Omit for platform-wide aggregates.",
    ),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Per-organization usage summary, retention buckets, and experiment/eval counts.
    Admins with tenant bypass may omit organization_id for platform-wide totals.
    """
    oid = _resolve_org_scope(user, organization_id)

    ev_totals = await _event_totals(db, oid)
    top_view = await _top_for_org(db, oid, "view", 15)
    top_dl = await _top_for_org(db, oid, "download", 15)
    retention = await _retention_buckets(db, oid)

    eq_exp = select(func.count()).select_from(ExperimentRun)
    eq_eval = select(func.count()).select_from(EvaluationRun)
    if oid:
        eq_exp = eq_exp.where(ExperimentRun.organization_id == oid)
        eq_eval = eq_eval.where(EvaluationRun.organization_id == oid)
    exp_count = int((await db.execute(eq_exp)).scalar() or 0)
    eval_count = int((await db.execute(eq_eval)).scalar() or 0)

    storage_bytes = await _artifact_module_storage_bytes(db, oid)
    catalog_events_24h = await _usage_events_since_interval(db, oid, "interval '24 hours'")
    catalog_events_7d = await _usage_events_since_interval(db, oid, "interval '7 days'")
    top_users = await _top_users_by_usage(db, oid, 12)

    return {
        "organization_id": oid,
        "usage_event_totals": ev_totals,
        "top_assets_view": top_view,
        "top_assets_download": top_dl,
        "usage_retention_buckets": retention,
        "experiment_runs_count": exp_count,
        "evaluation_runs_count": eval_count,
        "artifact_module_storage_bytes": storage_bytes,
        "catalog_usage_events_last_24h": catalog_events_24h,
        "catalog_usage_events_last_7d": catalog_events_7d,
        "top_users_by_catalog_events": top_users,
    }
