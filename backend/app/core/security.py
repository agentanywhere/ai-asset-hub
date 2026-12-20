"""Authentication dependencies and role-based access control."""
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader, HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.token_revocation import (
    TokenRevocationUnavailable,
    is_access_token_revoked,
)
from app.core.auth import (
    decode_access_token,
    hash_api_key,
    verify_api_key_prefix,
)
from app.models import User, ApiKey, Role

# Bearer token (JWT) from Authorization header or cookie (for UI)
HTTP_BEARER = HTTPBearer(auto_error=False)
API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)
AUTH_COOKIE_NAME = "auth_token"


def get_bearer_token_optional(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTP_BEARER)],
    request: Request,
) -> str | None:
    """JWT from Authorization: Bearer or from auth_token cookie (for browser)."""
    if credentials:
        return credentials.credentials
    return request.cookies.get(AUTH_COOKIE_NAME)


async def get_current_user_optional(
    bearer_token: Annotated[str | None, Depends(get_bearer_token_optional)],
    api_key: Annotated[str | None, Depends(API_KEY_HEADER)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User | None:
    """Return authenticated user or None."""
    # 1) Try Bearer JWT (header or cookie)
    if bearer_token:
        payload = decode_access_token(bearer_token)
        if payload and payload.get("sub"):
            try:
                revoked = await is_access_token_revoked(payload)
            except TokenRevocationUnavailable as exc:
                # Fail closed: admitting a token when the denylist cannot be
                # consulted would silently undo logout revocation. Use 503 to
                # distinguish an auth-infrastructure outage from bad credentials.
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Authentication revocation check unavailable",
                ) from exc
            if revoked:
                payload = None
        if payload and payload.get("sub"):
            result = await db.execute(
                select(User).where(User.id == payload["sub"], User.is_active == True)
            )
            user = result.scalar_one_or_none()
            if user:
                return user
    # 2) Try API key (header)
    if api_key and verify_api_key_prefix(api_key):
        key_hash = hash_api_key(api_key)
        result = await db.execute(
            select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
        )
        key_row = result.scalar_one_or_none()
        if key_row:
            result = await db.execute(
                select(User).where(User.id == key_row.user_id, User.is_active == True)
            )
            user = result.scalar_one_or_none()
            if user:
                return user
    return None


async def get_current_user(
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> User:
    """Require authentication. Raises 401 if not authenticated."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_roles(*allowed: Role):
    """Dependency factory: require current user to have one of the given roles."""

    async def _require(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return Depends(_require)
