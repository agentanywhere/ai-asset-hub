"""Append-only unified audit log (security + governance)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.siem_audit import emit_audit_syslog_async
from app.models import AuditEvent


async def record_audit_event(
    db: AsyncSession,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_user_id: str | None = None,
    details: dict | None = None,
) -> None:
    ev = AuditEvent(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_user_id=actor_user_id,
        details=details,
    )
    db.add(ev)
    await db.flush()
    await db.refresh(ev)
    emit_audit_syslog_async(
        event_id=ev.id,
        created_at=ev.created_at,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_user_id=actor_user_id,
        details=details,
    )
