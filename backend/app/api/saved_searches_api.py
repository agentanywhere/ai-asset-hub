"""Saved searches / collections (C3)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.database import get_db
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.security import get_current_user
from app.models import User
from app.models.saved_search import SavedSearch
from app.schemas.saved_search_schema import SavedSearchCreate, SavedSearchRead

router = APIRouter(
    prefix="/saved-searches", tags=["saved-searches"],
    route_class=CommitBeforeResponseRoute,
)


@router.get("", response_model=list[SavedSearchRead])
async def list_saved_searches(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(SavedSearch)
        .where(SavedSearch.user_id == current_user.id)
        .order_by(SavedSearch.created_at.desc())
    )
    return [SavedSearchRead.model_validate(r) for r in result.scalars().all()]


@router.post("", response_model=SavedSearchRead, status_code=201)
async def create_saved_search(
    body: SavedSearchCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    saved = SavedSearch(
        user_id=current_user.id,
        name=body.name,
        params=body.params,
    )
    db.add(saved)
    await db.flush()
    await record_audit_event(
        db,
        action="saved_search.create",
        resource_type="saved_search",
        resource_id=str(saved.id),
        actor_user_id=current_user.id,
        details={"name": saved.name},
    )
    await db.refresh(saved)
    return SavedSearchRead.model_validate(saved)


@router.get("/{search_id}", response_model=SavedSearchRead)
async def get_saved_search(
    search_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(SavedSearch).where(
            SavedSearch.id == search_id,
            SavedSearch.user_id == current_user.id,
        )
    )
    saved = result.scalar_one_or_none()
    if not saved:
        raise HTTPException(status_code=404, detail="Saved search not found")
    return SavedSearchRead.model_validate(saved)


@router.delete("/{search_id}", status_code=204)
async def delete_saved_search(
    search_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(SavedSearch).where(
            SavedSearch.id == search_id,
            SavedSearch.user_id == current_user.id,
        )
    )
    saved = result.scalar_one_or_none()
    if not saved:
        raise HTTPException(status_code=404, detail="Saved search not found")
    await db.delete(saved)
    await db.flush()
    await record_audit_event(
        db,
        action="saved_search.delete",
        resource_type="saved_search",
        resource_id=search_id,
        actor_user_id=current_user.id,
        details={"name": saved.name},
    )
    return None
