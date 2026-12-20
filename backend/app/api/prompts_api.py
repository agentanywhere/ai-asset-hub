"""Prompts API: factory-generated CRUD/versions plus prompt-specific preview route."""
import re

from fastapi import Depends, HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api._asset_router import build_asset_router
from app.api.asset_configs import PROMPT_CONFIG
from app.core.catalog_access import catalog_access_predicate
from app.core.database import get_db
from app.core.security import get_current_user
from app.models import User
from app.models.prompt_asset import PromptAsset, PromptVersion
from app.schemas.prompts_schema import PromptPreviewRequest, PromptPreviewResponse

router = build_asset_router(PROMPT_CONFIG)


def _render_prompt_template(template: str, variables: dict) -> str:
    def repl(m):
        key = m.group(1)
        return str(variables.get(key, m.group(0)))

    return re.sub(r"\{\{\s*(\w+)\s*\}\}", repl, template or "")


@router.post("/{prompt_id}/preview", response_model=PromptPreviewResponse, tags=["prompts"])
async def preview_prompt(
    prompt_id: str,
    body: PromptPreviewRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(PromptAsset)
        .options(selectinload(PromptAsset.versions))
        .where(
            and_(
                PromptAsset.id == prompt_id,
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
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Prompt not found")
    versions = list(asset.versions or [])
    if not versions:
        raise HTTPException(status_code=400, detail="No prompt versions to preview")
    chosen: PromptVersion | None = None
    if body.version:
        for v in versions:
            if v.version == body.version:
                chosen = v
                break
        if not chosen:
            raise HTTPException(status_code=400, detail="Version not found")
    else:
        chosen = max(versions, key=lambda v: v.created_at)
    rendered = _render_prompt_template(chosen.template, body.variables)
    return PromptPreviewResponse(rendered=rendered, version_used=chosen.version)
