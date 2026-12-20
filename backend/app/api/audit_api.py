"""Community audit-log read API."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.models import AuditEvent, Role, User
from app.schemas.audit_schema import AuditEventRead

router = APIRouter(
    prefix="/audit",
    tags=["audit"],
    route_class=CommitBeforeResponseRoute,
)


async def _fetch_audit_events(
    db: AsyncSession,
    *,
    action: str | None,
    resource_type: str | None,
    actor_user_id: str | None,
    since: datetime | None,
    until: datetime | None,
    limit: int,
) -> list[AuditEvent]:
    stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if resource_type:
        stmt = stmt.where(AuditEvent.resource_type == resource_type)
    if actor_user_id:
        stmt = stmt.where(AuditEvent.actor_user_id == actor_user_id)
    if since:
        stmt = stmt.where(AuditEvent.created_at >= since)
    if until:
        stmt = stmt.where(AuditEvent.created_at <= until)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get("/events", response_model=list[AuditEventRead])
async def list_audit_events(
    action: str | None = Query(None),
    resource_type: str | None = Query(None),
    actor_user_id: str | None = Query(None, max_length=36),
    since: datetime | None = Query(None, description="ISO8601 lower bound (inclusive)"),
    until: datetime | None = Query(None, description="ISO8601 upper bound (inclusive)"),
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    _: User = require_roles(Role.ADMIN),
):
    """Read your own audit log. Export, SIEM, and pruning are Commercial."""
    rows = await _fetch_audit_events(
        db,
        action=action,
        resource_type=resource_type,
        actor_user_id=actor_user_id,
        since=since,
        until=until,
        limit=limit,
    )
    return [AuditEventRead.model_validate(event) for event in rows]
