"""
Global AI Asset Search.
Keyword + optional semantic search (C2). Faceted filter by asset_type, owner, tag.
"""
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, exists, or_, select
from pydantic import BaseModel
from typing import Literal
from math import log1p

from app.core.config import settings
from app.core.database import get_db
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.security import get_current_user
from app.core.org_budgets import ensure_external_api_budget_allows, increment_external_api_calls
from app.core.tenancy import catalog_asset_scope
from app.core.catalog_access import catalog_access_predicate
from app.core.analytics import get_popularity_map
from app.core.embeddings import get_embedding, cosine_similarity
from app.models import User
from app.models.model_asset import ModelAsset, ModelVersion
from app.models.dataset_asset import DatasetAsset
from app.models.prompt_asset import PromptAsset
from app.models.application_asset import ApplicationAsset
from app.models.tool_asset import ToolAsset
from app.models.artifact_asset import ArtifactAsset
from app.models.asset_embedding import AssetEmbedding
from app.models.module_hub import ModuleAsset

router = APIRouter(
    prefix="/search", tags=["search"],
    route_class=CommitBeforeResponseRoute,
)

SEMANTIC_FALLBACK_HEADER = "X-Semantic-Search-Fallback"

AssetType = Literal["model", "dataset", "prompt", "application", "tool", "artifact", "module"]


class SearchResultItem(BaseModel):
    asset_type: str
    id: str
    name: str
    description: str | None
    owner: str | None
    tags: list[str] | None
    has_content: bool | None = None
    content_kind: str | None = None

    class Config:
        from_attributes = False


def _tag_filter(tags_col, tag: str | None):
    if not tag:
        return True
    return (tags_col.isnot(None)) & (tags_col.contains([tag]))


def _keyword_filter(name_col, description_col, term: str):
    """Every whitespace-separated word must appear in the name or the description.

    A contiguous ``%risk model%`` match misses ``finance-risk-model``; matching
    word by word finds it.
    """
    return and_(
        *(
            or_(name_col.ilike(f"%{word}%"), description_col.ilike(f"%{word}%"))
            for word in term.split()
        )
    )


async def _semantic_search(
    q: str,
    asset_type: AssetType | None,
    owner: str | None,
    tag: str | None,
    limit: int,
    db: AsyncSession,
    user: User,
) -> list[SearchResultItem]:
    await ensure_external_api_budget_allows(db, user.organization_id, 1)
    query_emb = get_embedding(q)
    if not query_emb:
        return []
    await increment_external_api_calls(db, user.organization_id, 1)
    types = [asset_type] if asset_type else ["model", "dataset", "prompt", "application", "tool", "artifact", "module"]
    stmt = select(AssetEmbedding).where(AssetEmbedding.asset_type.in_(types))
    r = await db.execute(stmt)
    rows = r.scalars().all()
    scored = [(row.asset_type, row.asset_id, cosine_similarity(query_emb, row.embedding)) for row in rows]
    scored.sort(key=lambda x: -x[2])
    pool_n = min(len(scored), max(limit * 6, limit))
    blend_slice = scored[:pool_n]
    popularity_sem = await get_popularity_map(
        db,
        asset_ids=[aid for _, aid, _ in blend_slice],
        asset_types=types,
        event_type="view",
    )
    pop_weight = 0.14

    def _sem_blended(row: tuple[str, str, float]) -> float:
        _, aid, cos_s = row
        v = popularity_sem.get(aid, 0)
        pn = min(1.0, log1p(v) / log1p(80.0)) if v > 0 else 0.0
        return cos_s * (1.0 - pop_weight) + pn * pop_weight

    blend_slice.sort(key=_sem_blended, reverse=True)
    top = [(t, aid) for t, aid, _ in blend_slice[: max(limit * 3, limit)]]
    if not top:
        return []
    id_by_type: dict[str, list[str]] = {}
    for t, aid in top:
        id_by_type.setdefault(t, []).append(aid)
    results: list[SearchResultItem] = []
    for atype, ids in id_by_type.items():
        if atype == "model":
            st = select(ModelAsset).where(
                and_(
                    ModelAsset.id.in_(ids),
                    catalog_access_predicate(
                        ModelAsset.organization_id,
                        ModelAsset.project_id,
                        ModelAsset.id,
                        ModelAsset.approval_status,
                        "model",
                        user,
                archived_at_column=ModelAsset.archived_at,
            ),
                )
            )
            for row in (await db.execute(st)).scalars().all():
                if owner and row.owner != owner:
                    continue
                if tag and (not row.tags or tag not in row.tags):
                    continue
                results.append(SearchResultItem(asset_type="model", id=row.id, name=row.name, description=row.description, owner=row.owner, tags=row.tags or []))
        elif atype == "dataset":
            st = select(DatasetAsset).where(
                and_(
                    DatasetAsset.id.in_(ids),
                    catalog_access_predicate(
                        DatasetAsset.organization_id,
                        DatasetAsset.project_id,
                        DatasetAsset.id,
                        DatasetAsset.approval_status,
                        "dataset",
                        user,
                archived_at_column=DatasetAsset.archived_at,
            ),
                )
            )
            for row in (await db.execute(st)).scalars().all():
                if owner and row.owner != owner:
                    continue
                if tag and (not row.tags or tag not in row.tags):
                    continue
                results.append(SearchResultItem(asset_type="dataset", id=row.id, name=row.name, description=row.description, owner=row.owner, tags=row.tags or []))
        elif atype == "prompt":
            st = select(PromptAsset).where(
                and_(
                    PromptAsset.id.in_(ids),
                    catalog_access_predicate(
                        PromptAsset.organization_id,
                        PromptAsset.project_id,
                        PromptAsset.id,
                        PromptAsset.approval_status,
                        "prompt",
                        user,
                archived_at_column=PromptAsset.archived_at,
            ),
                )
            )
            for row in (await db.execute(st)).scalars().all():
                if owner and row.owner != owner:
                    continue
                if tag and (not row.tags or tag not in row.tags):
                    continue
                results.append(SearchResultItem(asset_type="prompt", id=row.id, name=row.name, description=row.description, owner=row.owner, tags=row.tags or []))
        elif atype == "application":
            st = select(ApplicationAsset).where(
                and_(
                    ApplicationAsset.id.in_(ids),
                    catalog_access_predicate(
                        ApplicationAsset.organization_id,
                        ApplicationAsset.project_id,
                        ApplicationAsset.id,
                        ApplicationAsset.approval_status,
                        "application",
                        user,
                archived_at_column=ApplicationAsset.archived_at,
            ),
                )
            )
            for row in (await db.execute(st)).scalars().all():
                if owner and row.owner != owner:
                    continue
                if tag and (not row.tags or tag not in row.tags):
                    continue
                results.append(SearchResultItem(asset_type="application", id=row.id, name=row.name, description=row.description, owner=row.owner, tags=row.tags or []))
        elif atype == "tool":
            st = select(ToolAsset).where(
                and_(
                    ToolAsset.id.in_(ids),
                    catalog_access_predicate(
                        ToolAsset.organization_id,
                        ToolAsset.project_id,
                        ToolAsset.id,
                        ToolAsset.approval_status,
                        "tool",
                        user,
                archived_at_column=ToolAsset.archived_at,
            ),
                )
            )
            for row in (await db.execute(st)).scalars().all():
                if owner and row.owner != owner:
                    continue
                if tag and (not row.tags or tag not in row.tags):
                    continue
                results.append(SearchResultItem(asset_type="tool", id=row.id, name=row.name, description=row.description, owner=row.owner, tags=row.tags or []))
        elif atype == "artifact":
            st = select(ArtifactAsset).where(
                and_(
                    ArtifactAsset.id.in_(ids),
                    catalog_access_predicate(
                        ArtifactAsset.organization_id,
                        ArtifactAsset.project_id,
                        ArtifactAsset.id,
                        ArtifactAsset.approval_status,
                        "artifact",
                        user,
                archived_at_column=ArtifactAsset.archived_at,
            ),
                )
            )
            for row in (await db.execute(st)).scalars().all():
                if owner and row.owner != owner:
                    continue
                if tag and (not row.tags or tag not in row.tags):
                    continue
                results.append(SearchResultItem(asset_type="artifact", id=row.id, name=row.name, description=row.description, owner=row.owner, tags=row.tags or []))
        elif atype == "module":
            st = select(ModuleAsset).where(
                and_(ModuleAsset.id.in_(ids), catalog_asset_scope(ModuleAsset.organization_id, ModuleAsset.project_id, user))
            )
            for row in (await db.execute(st)).scalars().all():
                if owner and row.owner != owner:
                    continue
                if tag and (not row.tags or tag not in row.tags):
                    continue
                results.append(SearchResultItem(asset_type="module", id=row.id, name=row.name, description=row.description, owner=row.owner, tags=row.tags or []))
    order = {aid: i for i, (_, aid) in enumerate(top)}
    results.sort(key=lambda x: order.get(x.id, 999))
    return results[:limit]


@router.get("", response_model=list[SearchResultItem])
async def search_assets(
    q: str | None = Query(None, description="Keyword search (name, description)"),
    asset_type: AssetType | None = Query(None, description="Filter by asset type"),
    owner: str | None = Query(None, description="Filter by owner"),
    tag: str | None = Query(None, description="Filter by tag"),
    task: str | None = Query(None, description="Filter models by version task (latest matching version)"),
    framework: str | None = Query(None, description="Filter models by version framework"),
    license: str | None = Query(None, description="Filter models by asset license"),
    status: str | None = Query(None, description="Filter applications/tools by status"),
    data_sensitivity: str | None = Query(
        None, description="Filter catalog assets by data_sensitivity (models/datasets/prompts/artifacts/applications/tools)"
    ),
    export_controlled: bool | None = Query(None, description="Filter by export-controlled flag"),
    content_kind: str | None = Query(
        None,
        description=(
            "Filter model versions by content kind "
            "(none, uploaded, external_uri, presigned, inline, artifact_ref). "
            "Archived assets are always excluded."
        ),
    ),
    semantic: bool = Query(False, description="Use semantic search (embeddings); requires OPENAI_API_KEY and backfill"),
    limit: int = Query(50, ge=1, le=100),
    response: Response = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if semantic and (q or "").strip():
        if not (settings.openai_api_key or "").strip():
            # Say so instead of silently returning keyword results as if they were semantic.
            response.headers[SEMANTIC_FALLBACK_HEADER] = "not_configured"
        else:
            sem = await _semantic_search((q or "").strip(), asset_type, owner, tag, limit, db, user)
            if sem:
                return sem
            response.headers[SEMANTIC_FALLBACK_HEADER] = "no_matches"
    # content_kind facet: when provided, narrow model results to those having at
    # least one version with the requested content_kind. For other asset types
    # without versioned content, content_kind is documented as not applicable.
    results: list[SearchResultItem] = []
    term = (q or "").strip().lower()
    types = [asset_type] if asset_type else ["model", "dataset", "prompt", "application", "tool", "artifact", "module"]
    per_type_limit = max(1, limit // len(types))

    async def add_model():
        stmt = select(ModelAsset).where(
            catalog_access_predicate(
                ModelAsset.organization_id,
                ModelAsset.project_id,
                ModelAsset.id,
                ModelAsset.approval_status,
                "model",
                user,
                archived_at_column=ModelAsset.archived_at,
            )
        )
        if term:
            stmt = stmt.where(_keyword_filter(ModelAsset.name, ModelAsset.description, term))
        if owner:
            stmt = stmt.where(ModelAsset.owner == owner)
        if tag:
            stmt = stmt.where(_tag_filter(ModelAsset.tags, tag))
        if license:
            stmt = stmt.where(ModelAsset.license == license)
        if data_sensitivity:
            stmt = stmt.where(ModelAsset.data_sensitivity == data_sensitivity)
        if export_controlled is not None:
            stmt = stmt.where(ModelAsset.export_controlled == export_controlled)
        if task:
            stmt = stmt.where(
                exists().where(ModelVersion.model_id == ModelAsset.id, ModelVersion.task == task)
            )
        if framework:
            stmt = stmt.where(
                exists().where(ModelVersion.model_id == ModelAsset.id, ModelVersion.framework == framework)
            )
        if content_kind:
            stmt = stmt.where(
                exists().where(
                    ModelVersion.model_id == ModelAsset.id,
                    ModelVersion.content_kind == content_kind,
                )
            )
        stmt = stmt.order_by(ModelAsset.created_at.desc()).limit(per_type_limit)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            results.append(SearchResultItem(
                asset_type="model",
                id=row.id,
                name=row.name,
                description=row.description,
                owner=row.owner,
                tags=row.tags or [],
            ))

    async def add_dataset():
        stmt = select(DatasetAsset).where(
            catalog_access_predicate(
                DatasetAsset.organization_id,
                DatasetAsset.project_id,
                DatasetAsset.id,
                DatasetAsset.approval_status,
                "dataset",
                user,
                archived_at_column=DatasetAsset.archived_at,
            )
        )
        if term:
            stmt = stmt.where(_keyword_filter(DatasetAsset.name, DatasetAsset.description, term))
        if owner:
            stmt = stmt.where(DatasetAsset.owner == owner)
        if tag:
            stmt = stmt.where(_tag_filter(DatasetAsset.tags, tag))
        if data_sensitivity:
            stmt = stmt.where(DatasetAsset.data_sensitivity == data_sensitivity)
        if export_controlled is not None:
            stmt = stmt.where(DatasetAsset.export_controlled == export_controlled)
        stmt = stmt.order_by(DatasetAsset.created_at.desc()).limit(per_type_limit)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            results.append(SearchResultItem(
                asset_type="dataset",
                id=row.id,
                name=row.name,
                description=row.description,
                owner=row.owner,
                tags=row.tags or [],
            ))

    async def add_prompt():
        stmt = select(PromptAsset).where(
            catalog_access_predicate(
                PromptAsset.organization_id,
                PromptAsset.project_id,
                PromptAsset.id,
                PromptAsset.approval_status,
                "prompt",
                user,
                archived_at_column=PromptAsset.archived_at,
            )
        )
        if term:
            stmt = stmt.where(_keyword_filter(PromptAsset.name, PromptAsset.description, term))
        if owner:
            stmt = stmt.where(PromptAsset.owner == owner)
        if tag:
            stmt = stmt.where(_tag_filter(PromptAsset.tags, tag))
        if data_sensitivity:
            stmt = stmt.where(PromptAsset.data_sensitivity == data_sensitivity)
        if export_controlled is not None:
            stmt = stmt.where(PromptAsset.export_controlled == export_controlled)
        stmt = stmt.order_by(PromptAsset.created_at.desc()).limit(per_type_limit)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            results.append(SearchResultItem(
                asset_type="prompt",
                id=row.id,
                name=row.name,
                description=row.description,
                owner=row.owner,
                tags=row.tags or [],
            ))

    async def add_application():
        stmt = select(ApplicationAsset).where(
            catalog_access_predicate(
                ApplicationAsset.organization_id,
                ApplicationAsset.project_id,
                ApplicationAsset.id,
                ApplicationAsset.approval_status,
                "application",
                user,
                archived_at_column=ApplicationAsset.archived_at,
            )
        )
        if term:
            stmt = stmt.where(_keyword_filter(ApplicationAsset.name, ApplicationAsset.description, term))
        if owner:
            stmt = stmt.where(ApplicationAsset.owner == owner)
        if tag:
            stmt = stmt.where(_tag_filter(ApplicationAsset.tags, tag))
        if task:
            stmt = stmt.where(ApplicationAsset.task == task)
        if framework:
            stmt = stmt.where(ApplicationAsset.framework == framework)
        if license:
            stmt = stmt.where(ApplicationAsset.license == license)
        if status:
            stmt = stmt.where(ApplicationAsset.status == status)
        if data_sensitivity:
            stmt = stmt.where(ApplicationAsset.data_sensitivity == data_sensitivity)
        if export_controlled is not None:
            stmt = stmt.where(ApplicationAsset.export_controlled == export_controlled)
        stmt = stmt.order_by(ApplicationAsset.created_at.desc()).limit(per_type_limit)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            results.append(SearchResultItem(
                asset_type="application",
                id=row.id,
                name=row.name,
                description=row.description,
                owner=row.owner,
                tags=row.tags or [],
            ))

    async def add_tool():
        stmt = select(ToolAsset).where(
            catalog_access_predicate(
                ToolAsset.organization_id,
                ToolAsset.project_id,
                ToolAsset.id,
                ToolAsset.approval_status,
                "tool",
                user,
                archived_at_column=ToolAsset.archived_at,
            )
        )
        if term:
            stmt = stmt.where(_keyword_filter(ToolAsset.name, ToolAsset.description, term))
        if owner:
            stmt = stmt.where(ToolAsset.owner == owner)
        if tag:
            stmt = stmt.where(_tag_filter(ToolAsset.tags, tag))
        if task:
            stmt = stmt.where(ToolAsset.task == task)
        if framework:
            stmt = stmt.where(ToolAsset.framework == framework)
        if license:
            stmt = stmt.where(ToolAsset.license == license)
        if status:
            stmt = stmt.where(ToolAsset.status == status)
        if data_sensitivity:
            stmt = stmt.where(ToolAsset.data_sensitivity == data_sensitivity)
        if export_controlled is not None:
            stmt = stmt.where(ToolAsset.export_controlled == export_controlled)
        stmt = stmt.order_by(ToolAsset.created_at.desc()).limit(per_type_limit)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            results.append(SearchResultItem(
                asset_type="tool",
                id=row.id,
                name=row.name,
                description=row.description,
                owner=row.owner,
                tags=row.tags or [],
            ))

    async def add_artifact():
        stmt = select(ArtifactAsset).where(
            catalog_access_predicate(
                ArtifactAsset.organization_id,
                ArtifactAsset.project_id,
                ArtifactAsset.id,
                ArtifactAsset.approval_status,
                "artifact",
                user,
                archived_at_column=ArtifactAsset.archived_at,
            )
        )
        if term:
            stmt = stmt.where(_keyword_filter(ArtifactAsset.name, ArtifactAsset.description, term))
        if owner:
            stmt = stmt.where(ArtifactAsset.owner == owner)
        if tag:
            stmt = stmt.where(_tag_filter(ArtifactAsset.tags, tag))
        if data_sensitivity:
            stmt = stmt.where(ArtifactAsset.data_sensitivity == data_sensitivity)
        if export_controlled is not None:
            stmt = stmt.where(ArtifactAsset.export_controlled == export_controlled)
        stmt = stmt.order_by(ArtifactAsset.created_at.desc()).limit(per_type_limit)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            results.append(SearchResultItem(
                asset_type="artifact",
                id=row.id,
                name=row.name,
                description=row.description,
                owner=row.owner,
                tags=row.tags or [],
            ))

    async def add_module():
        stmt = select(ModuleAsset).where(catalog_asset_scope(ModuleAsset.organization_id, ModuleAsset.project_id, user))
        if term:
            stmt = stmt.where(_keyword_filter(ModuleAsset.name, ModuleAsset.description, term))
        if owner:
            stmt = stmt.where(ModuleAsset.owner == owner)
        if tag:
            stmt = stmt.where(_tag_filter(ModuleAsset.tags, tag))
        stmt = stmt.order_by(ModuleAsset.created_at.desc()).limit(per_type_limit)
        r = await db.execute(stmt)
        for row in r.scalars().all():
            results.append(SearchResultItem(
                asset_type="module",
                id=row.id,
                name=row.name,
                description=row.description,
                owner=row.owner,
                tags=row.tags or [],
            ))

    if "model" in types:
        await add_model()
    if "dataset" in types:
        await add_dataset()
    if "prompt" in types:
        await add_prompt()
    if "application" in types:
        await add_application()
    if "tool" in types:
        await add_tool()
    if "artifact" in types:
        await add_artifact()
    if "module" in types:
        await add_module()

    # Ranked keyword search: relevance + popularity + recency.
    popularity = await get_popularity_map(
        db,
        asset_ids=[r.id for r in results],
        asset_types=types,
        event_type="view",
    )

    def _score(item: SearchResultItem) -> float:
        score = 0.0
        if term:
            name = (item.name or "").lower()
            desc = (item.description or "").lower()
            tags = [t.lower() for t in (item.tags or [])]
            if name == term:
                score += 6.0
            if term in name:
                score += 3.0
            if term in desc:
                score += 1.5
            if any(term in t for t in tags):
                score += 2.0
        # popularity (log-like cap)
        views = popularity.get(item.id, 0)
        score += min(3.0, (log1p(views) / log1p(80.0)) * 3.0)

        # recency bonus from source table created_at not available here directly;
        # approximate with id order already created_at desc per type.
        return score

    ranked = sorted(results, key=_score, reverse=True)
    return ranked[:limit]
