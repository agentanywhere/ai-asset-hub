"""JWT revocation backed by Redis: per token (logout) and per user (password change).

Revoked JTIs expire with their access tokens, so the denylist needs no sweeper.
A per-user cutoff (``revoke_user_tokens``) rejects every token for that user
issued at or before the cutoff; it expires once the longest-lived token issued
before it would have expired anyway.
"""
from __future__ import annotations

import math
import time
from typing import Any

from app.core.config import settings

_KEY_PREFIX = "auth:revoked:"
_USER_CUTOFF_PREFIX = "auth:user-revoked-before:"
# Slack added to the per-user cutoff TTL so clock skew between pods cannot let a
# token outlive its cutoff record.
_USER_CUTOFF_TTL_SLACK_SECONDS = 300
_redis_client = None


class TokenRevocationUnavailable(RuntimeError):
    """Redis could not answer a security-critical revocation operation."""


def _issued_at_ms(payload: dict[str, Any]) -> int | None:
    """Issue time in ms. Tokens without ``iat_ms`` count as issued at the START
    of their ``iat`` second, so a cutoff later in that second rejects them."""
    value = payload.get("iat_ms")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    iat = payload.get("iat")
    if isinstance(iat, (int, float)) and not isinstance(iat, bool):
        return int(iat) * 1000
    return None


def _jti(payload: dict[str, Any]) -> str | None:
    value = payload.get("jti")
    if not isinstance(value, str) or not value.strip():
        return None
    return value


async def _get_redis():
    global _redis_client
    if not settings.redis_url:
        raise TokenRevocationUnavailable("REDIS_URL is not configured")
    if _redis_client is None:
        try:
            from redis import asyncio as aioredis

            client = aioredis.from_url(settings.redis_url, decode_responses=True)
            await client.ping()
            _redis_client = client
        except Exception as exc:  # noqa: BLE001
            _redis_client = None
            raise TokenRevocationUnavailable("Redis revocation store is unavailable") from exc
    return _redis_client


async def is_access_token_revoked(payload: dict[str, Any]) -> bool:
    """Return whether a decoded access token must be rejected.

    Legacy tokens without ``jti`` are rejected immediately. This deliberately
    invalidates pre-deployment sessions rather than leaving an unrevokable
    one-hour compatibility window.
    """
    global _redis_client
    jti = _jti(payload)
    if jti is None:
        return True
    try:
        client = await _get_redis()
        if await client.exists(f"{_KEY_PREFIX}{jti}"):
            return True
        sub = payload.get("sub")
        cutoff = None
        if sub is not None:
            cutoff = await client.get(f"{_USER_CUTOFF_PREFIX}{sub}")
    except TokenRevocationUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        _redis_client = None
        raise TokenRevocationUnavailable("Redis revocation lookup failed") from exc
    if cutoff is None:
        return False
    issued = _issued_at_ms(payload)
    if issued is None:
        return True
    try:
        return issued <= int(float(cutoff))
    except (TypeError, ValueError):
        # An unreadable cutoff must not silently admit the token.
        return True


async def revoke_user_tokens(user_id: str) -> int:
    """Reject every access token for ``user_id`` issued up to now.

    Used on password change and password reset. Returns the cutoff in ms;
    tokens minted after this call (``iat_ms`` greater than the cutoff) are
    accepted, so the caller may hand the acting session a fresh token.
    """
    global _redis_client
    cutoff_ms = int(time.time() * 1000)
    ttl = settings.access_token_expire_minutes * 60 + _USER_CUTOFF_TTL_SLACK_SECONDS
    try:
        client = await _get_redis()
        await client.set(f"{_USER_CUTOFF_PREFIX}{user_id}", str(cutoff_ms), ex=ttl)
    except TokenRevocationUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        _redis_client = None
        raise TokenRevocationUnavailable("Redis revocation write failed") from exc
    return cutoff_ms


async def revoke_access_token(payload: dict[str, Any]) -> str:
    """Denylist one token until its JWT expiry and return its JTI."""
    global _redis_client
    jti = _jti(payload)
    exp = payload.get("exp")
    if jti is None or not isinstance(exp, (int, float)):
        raise ValueError("Access token is missing jti or exp")
    ttl = max(1, math.ceil(float(exp) - time.time()))
    try:
        client = await _get_redis()
        await client.set(f"{_KEY_PREFIX}{jti}", "1", ex=ttl)
    except TokenRevocationUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        _redis_client = None
        raise TokenRevocationUnavailable("Redis revocation write failed") from exc
    return jti


async def reset_revocation_client_for_tests() -> None:
    """Dispose the cached Redis client between isolated tests."""
    global _redis_client
    client = _redis_client
    _redis_client = None
    if client is not None:
        await client.aclose()
