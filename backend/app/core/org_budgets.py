"""Optional Commercial budget hooks used by Community search and embeddings."""
from __future__ import annotations

from app.core.commercial_plugin import get_commercial_module


def _implementation():
    return get_commercial_module("core.org_budgets")


async def _call(name: str, *args, **kwargs) -> None:
    module = _implementation()
    if module:
        await getattr(module, name)(*args, **kwargs)


async def increment_embedding_calls(db, organization_id, n: int = 1) -> None:
    await _call("increment_embedding_calls", db, organization_id, n)


async def increment_external_api_calls(db, organization_id, n: int = 1) -> None:
    await _call("increment_external_api_calls", db, organization_id, n)


async def ensure_embedding_budget_allows(db, organization_id, planned_calls: int = 1) -> None:
    await _call("ensure_embedding_budget_allows", db, organization_id, planned_calls)


async def ensure_external_api_budget_allows(db, organization_id, planned_calls: int = 1) -> None:
    await _call("ensure_external_api_budget_allows", db, organization_id, planned_calls)
