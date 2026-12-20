"""Community direct lineage edge API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.models import Role, User
from app.models.prd_extensions import LineageEdge
from app.schemas.prd_schema import LineageEdgeCreate, LineageEdgeRead

router = APIRouter(
    prefix="/lineage",
    tags=["lineage"],
    route_class=CommitBeforeResponseRoute,
)


async def _direct_edges(
    db: AsyncSession, *, asset_type: str, asset_id: str
) -> list[LineageEdge]:
    stmt = select(LineageEdge).where(
        or_(
            (LineageEdge.from_asset_type == asset_type)
            & (LineageEdge.from_asset_id == asset_id),
            (LineageEdge.to_asset_type == asset_type)
            & (LineageEdge.to_asset_id == asset_id),
        )
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get("/neighbors")
async def get_lineage_neighbors(
    asset_type: str = Query(..., max_length=32),
    asset_id: str = Query(..., max_length=36),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Read direct parents and children. Graph visualisation is Commercial."""
    edges = await _direct_edges(db, asset_type=asset_type, asset_id=asset_id)
    parents: list[LineageEdgeRead] = []
    children: list[LineageEdgeRead] = []
    for edge in edges:
        read = LineageEdgeRead.model_validate(edge)
        if edge.to_asset_type == asset_type and edge.to_asset_id == asset_id:
            parents.append(read)
        if edge.from_asset_type == asset_type and edge.from_asset_id == asset_id:
            children.append(read)
    return {
        "asset_type": asset_type,
        "asset_id": asset_id,
        "parents": parents,
        "children": children,
    }


@router.post("/edges", response_model=LineageEdgeRead, status_code=201)
async def create_lineage_edge(
    body: LineageEdgeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.EDITOR, Role.ADMIN),
):
    """Record a direct parent/child edge."""
    edge = LineageEdge(
        from_asset_type=body.from_asset_type,
        from_asset_id=body.from_asset_id,
        to_asset_type=body.to_asset_type,
        to_asset_id=body.to_asset_id,
        relation=body.relation,
    )
    db.add(edge)
    await db.flush()
    await record_audit_event(
        db,
        action="lineage.edge.create",
        resource_type="lineage_edge",
        resource_id=str(edge.id),
        actor_user_id=current_user.id,
        details={
            "from": f"{body.from_asset_type}:{body.from_asset_id}",
            "to": f"{body.to_asset_type}:{body.to_asset_id}",
            "relation": body.relation,
        },
    )
    await db.refresh(edge)
    return LineageEdgeRead.model_validate(edge)


@router.delete("/edges/{edge_id}", status_code=204)
async def delete_lineage_edge(
    edge_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.EDITOR, Role.ADMIN),
):
    """Remove a recorded edge."""
    result = await db.execute(select(LineageEdge).where(LineageEdge.id == edge_id))
    edge = result.scalar_one_or_none()
    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found")
    await db.delete(edge)
    await db.flush()
    await record_audit_event(
        db,
        action="lineage.edge.delete",
        resource_type="lineage_edge",
        resource_id=edge_id,
        actor_user_id=current_user.id,
        details={
            "from": f"{edge.from_asset_type}:{edge.from_asset_id}",
            "to": f"{edge.to_asset_type}:{edge.to_asset_id}",
            "relation": edge.relation,
        },
    )
