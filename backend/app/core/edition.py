"""
Edition gate: Community (OSS) vs Enterprise (commercial).

Principle: gate on organisational scale, never on capability. Never gate a
security primitive, provenance verification, the core object model, or the SDK.

Use ``require_enterprise()`` at the start of commercial-only endpoints.
See docs/EDITIONS.md for the feature split.
"""
from fastapi import HTTPException, status

from app.core.config import settings


def is_enterprise() -> bool:
    """True if the running edition is enterprise (commercial)."""
    return settings.edition == "enterprise"


def require_enterprise() -> None:
    """
    Raise 403 if the current edition is not enterprise.
    Call this at the start of commercial-only endpoints.
    When LICENSE_ENFORCEMENT is true, also requires a valid LICENSE_KEY JWT.
    """
    if not is_enterprise():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires the Commercial Edition. See docs/EDITIONS.md.",
        )
    from app.core.commercial_plugin import require_active_commercial_plugin

    require_active_commercial_plugin()


def require_cross_org_discovery() -> None:
    """Cross-organisation recommendations and discovery scope stay commercial."""
    require_enterprise()


def require_multi_backend_orchestration() -> None:
    """
    Choosing a storage backend is Community; orchestrating multiple backends in
    one deployment (per-asset placement across backends, per-tenant isolation of
    storage) is Commercial. Call this when a request asks for multi-backend
    behaviour rather than a single deployment default.
    """
    require_enterprise()
