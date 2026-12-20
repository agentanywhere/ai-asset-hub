"""Problem-details HTTP errors with machine-readable codes (Phase 3.7)."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException


def raise_problem(
    *,
    status_code: int,
    code: str,
    detail: str,
    field: str | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    """Raise HTTPException whose ``detail`` is a problem-details object."""
    body: dict[str, Any] = {"detail": detail, "code": code}
    if field is not None:
        body["field"] = field
    raise HTTPException(status_code=status_code, detail=body, headers=headers)


def problem(
    *,
    status_code: int,
    code: str,
    detail: str,
    field: str | None = None,
) -> HTTPException:
    body: dict[str, Any] = {"detail": detail, "code": code}
    if field is not None:
        body["field"] = field
    return HTTPException(status_code=status_code, detail=body)
