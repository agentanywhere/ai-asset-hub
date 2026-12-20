"""Analytics helpers: record usage and compute popularity."""

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usage_event import UsageEvent


async def record_usage(
    db: AsyncSession,
    *,
    event_type: str,
    asset_type: str,
    asset_id: str,
    user_id: str | None = None,
    organization_id: str | None = None,
) -> None:
    db.add(
        UsageEvent(
            event_type=event_type,
            asset_type=asset_type,
            asset_id=asset_id,
            user_id=user_id,
            organization_id=organization_id,
        )
    )
    await db.flush()


async def get_popularity_map(
    db: AsyncSession,
    *,
    asset_ids: list[str],
    asset_types: list[str] | None = None,
    event_type: str = "view",
) -> dict[str, int]:
    if not asset_ids:
        return {}
    stmt = (
        select(UsageEvent.asset_id, func.count(UsageEvent.id))
        .where(UsageEvent.asset_id.in_(asset_ids), UsageEvent.event_type == event_type)
        .group_by(UsageEvent.asset_id)
    )
    if asset_types:
        stmt = stmt.where(UsageEvent.asset_type.in_(asset_types))
    result = await db.execute(stmt)
    out: dict[str, int] = {}
    for aid, cnt in result.all():
        out[aid] = int(cnt or 0)
    return out

