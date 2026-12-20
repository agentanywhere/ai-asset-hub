"""Embedding backfill for semantic search (C2)."""
import logging
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.database import get_db
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.org_budgets import ensure_embedding_budget_allows, increment_embedding_calls
from app.core.embeddings import get_embedding
from app.core.security import require_roles
from app.models import User, Role
from app.models.asset_embedding import AssetEmbedding
from app.models.model_asset import ModelAsset
from app.models.dataset_asset import DatasetAsset
from app.models.prompt_asset import PromptAsset
from app.models.application_asset import ApplicationAsset
from app.models.tool_asset import ToolAsset
from app.models.artifact_asset import ArtifactAsset
from app.models.module_hub import ModuleAsset

router = APIRouter(
    prefix="/embed", tags=["embed"],
    route_class=CommitBeforeResponseRoute,
)
log = logging.getLogger(__name__)


def _text(name: str | None, description: str | None) -> str:
    return " ".join(filter(None, [name or "", description or ""])).strip() or ""


@router.post("/backfill")
async def backfill_embeddings(
    db: AsyncSession = Depends(get_db),
    current_user: User = require_roles(Role.ADMIN),
):
    """Compute and store embeddings for all assets. Requires OPENAI_API_KEY."""
    if not (settings.openai_api_key or "").strip():
        return {"status": "skipped", "message": "OPENAI_API_KEY not set. Semantic search disabled."}
    count = 0
    for model, asset_type in [
        (ModelAsset, "model"),
        (DatasetAsset, "dataset"),
        (PromptAsset, "prompt"),
        (ApplicationAsset, "application"),
        (ToolAsset, "tool"),
        (ArtifactAsset, "artifact"),
        (ModuleAsset, "module"),
    ]:
        r = await db.execute(select(model))
        for row in r.scalars().all():
            text = _text(getattr(row, "name", None), getattr(row, "description", None))
            if not text:
                continue
            oid = getattr(row, "organization_id", None)
            await ensure_embedding_budget_allows(db, oid, 1)
            emb = get_embedding(text)
            if not emb:
                continue
            existing = await db.execute(
                select(AssetEmbedding).where(
                    AssetEmbedding.asset_type == asset_type,
                    AssetEmbedding.asset_id == row.id,
                )
            )
            if existing.scalar_one_or_none():
                continue
            ae = AssetEmbedding(asset_type=asset_type, asset_id=row.id, embedding=emb)
            db.add(ae)
            await increment_embedding_calls(db, oid, 1)
            count += 1
    await db.flush()
    await record_audit_event(
        db,
        action="embedding.backfill",
        resource_type="embedding",
        actor_user_id=current_user.id,
        details={"embeddings_created": count},
    )
    return {"status": "ok", "embeddings_created": count}
