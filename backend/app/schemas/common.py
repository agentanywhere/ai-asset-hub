"""Shared API schemas: pagination envelope and problem-details (Phase 3)."""
from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str | None = None


class Page(BaseModel, Generic[T]):
    """Standard list envelope. Breaking change for v0.4; use ?envelope=false temporarily."""

    items: list[T]
    total: int
    skip: int = 0
    limit: int = 50


class ProblemDetail(BaseModel):
    detail: str
    code: str
    field: str | None = None
