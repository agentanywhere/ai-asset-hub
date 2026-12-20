"""Async-safe rate limiting (Phase 0.4).

Decision: implement an equivalent Redis/in-memory sliding-window limiter rather
than depending on ``slowapi``. Reasons:
  - Per-account login limits require reading the form body before bcrypt.
  - Dual keys (account + IP) with different windows are clearer in one module.
  - Redis is already in the stack; memory fallback keeps tests and single-node
    boots working without Redis.

Emit ``429`` with ``Retry-After``. Callers are responsible for audit on lockout.
"""
from __future__ import annotations

import ipaddress
import logging
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from threading import Lock
from typing import Deque

from fastapi import HTTPException, Request, status

from app.core.config import settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RateLimitRule:
    key: str
    limit: int
    window_seconds: int


class _MemoryStore:
    def __init__(self) -> None:
        self._buckets: dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _prune(self, q: Deque[float], cutoff: float) -> None:
        while q and q[0] < cutoff:
            q.popleft()

    def status(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds) without recording a hit."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            self._prune(q, cutoff)
            if len(q) >= limit:
                retry = max(1, int(window_seconds - (now - q[0])) + 1)
                return False, retry
            return True, 0

    def hit(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds) and record a hit when allowed."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            self._prune(q, cutoff)
            if len(q) >= limit:
                retry = max(1, int(window_seconds - (now - q[0])) + 1)
                return False, retry
            q.append(now)
            return True, 0


_memory = _MemoryStore()
_redis_client = None
_redis_failed = False


async def _get_redis():
    global _redis_client, _redis_failed
    if _redis_failed or not settings.redis_url:
        return None
    if _redis_client is not None:
        return _redis_client
    try:
        from redis import asyncio as aioredis

        _redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
        await _redis_client.ping()
        return _redis_client
    except Exception as e:  # noqa: BLE001 — fallback to memory is intentional
        log.warning("Rate limiter Redis unavailable, using memory store: %s", e)
        _redis_failed = True
        _redis_client = None
        return None


async def _redis_status(key: str, *, limit: int, window_seconds: int) -> tuple[bool, int] | None:
    client = await _get_redis()
    if client is None:
        return None
    now = time.time()
    try:
        await client.zremrangebyscore(key, 0, now - window_seconds)
        count = int(await client.zcard(key))
        if count >= limit:
            oldest = await client.zrange(key, 0, 0, withscores=True)
            retry = window_seconds
            if oldest:
                retry = max(1, int(window_seconds - (now - float(oldest[0][1]))) + 1)
            return False, retry
        return True, 0
    except Exception as e:  # noqa: BLE001
        log.warning("Rate limiter Redis error, falling back to memory: %s", e)
        return None


async def _redis_hit(key: str, *, limit: int, window_seconds: int) -> tuple[bool, int] | None:
    client = await _get_redis()
    if client is None:
        return None
    now = time.time()
    member = f"{now}:{time.time_ns()}"
    try:
        await client.zremrangebyscore(key, 0, now - window_seconds)
        count = int(await client.zcard(key))
        if count >= limit:
            oldest = await client.zrange(key, 0, 0, withscores=True)
            retry = window_seconds
            if oldest:
                retry = max(1, int(window_seconds - (now - float(oldest[0][1]))) + 1)
            return False, retry
        pipe = client.pipeline()
        pipe.zadd(key, {member: now})
        pipe.expire(key, window_seconds + 1)
        await pipe.execute()
        return True, 0
    except Exception as e:  # noqa: BLE001
        log.warning("Rate limiter Redis error, falling back to memory: %s", e)
        return None


def _raise_rate_limited(retry_after: int) -> None:
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail={
            "code": "rate_limit.exceeded",
            "message": f"Too many attempts. Try again in {retry_after} seconds.",
            "retry_after": retry_after,
        },
        headers={"Retry-After": str(retry_after)},
    )


async def assert_under_rate_limit(rule: RateLimitRule) -> None:
    """Raise HTTP 429 when the window is already exhausted (does not record a hit)."""
    redis_result = await _redis_status(
        rule.key, limit=rule.limit, window_seconds=rule.window_seconds
    )
    if redis_result is None:
        allowed, retry_after = _memory.status(
            rule.key, limit=rule.limit, window_seconds=rule.window_seconds
        )
    else:
        allowed, retry_after = redis_result
    if not allowed:
        _raise_rate_limited(retry_after)


async def record_rate_limit_hit(rule: RateLimitRule) -> None:
    """Record one attempt against the rule (used for failed logins)."""
    redis_result = await _redis_hit(
        rule.key, limit=rule.limit, window_seconds=rule.window_seconds
    )
    if redis_result is None:
        _memory.hit(rule.key, limit=rule.limit, window_seconds=rule.window_seconds)


async def check_rate_limit(rule: RateLimitRule) -> None:
    """Raise HTTP 429 with Retry-After when the rule is exceeded, and record a hit."""
    redis_result = await _redis_hit(rule.key, limit=rule.limit, window_seconds=rule.window_seconds)
    if redis_result is None:
        allowed, retry_after = _memory.hit(
            rule.key, limit=rule.limit, window_seconds=rule.window_seconds
        )
    else:
        allowed, retry_after = redis_result
    if not allowed:
        _raise_rate_limited(retry_after)


_IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


def _parse_trusted_proxies(raw: str) -> tuple[_IPNetwork, ...]:
    nets: list[_IPNetwork] = []
    for item in (raw or "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            nets.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            log.warning("TRUSTED_PROXIES entry %r is not an IP or CIDR; ignored", item)
    return tuple(nets)


_trusted_cache: tuple[str, tuple[_IPNetwork, ...]] | None = None


def _trusted_proxies() -> tuple[_IPNetwork, ...]:
    global _trusted_cache
    raw = settings.trusted_proxies or ""
    if _trusted_cache is None or _trusted_cache[0] != raw:
        _trusted_cache = (raw, _parse_trusted_proxies(raw))
    return _trusted_cache[1]


def _parse_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    value = value.strip()
    if value.startswith("[") and "]" in value:  # "[v6]:port"
        value = value[1 : value.index("]")]
    elif value.count(":") == 1:  # "v4:port"
        value = value.split(":", 1)[0]
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _is_trusted(addr, nets: tuple[_IPNetwork, ...]) -> bool:
    return any(addr.version == net.version and addr in net for net in nets)


def client_ip(request: Request) -> str:
    """Address the per-IP rate limits and audit records key on.

    ``X-Forwarded-For`` is believed only when the socket peer is listed in
    ``TRUSTED_PROXIES``. The header is then read from the right: each hop
    appends the address it received from, so the first entry that is not a
    trusted proxy is the client. Entries left of it are client-supplied and
    ignored. With ``TRUSTED_PROXIES`` empty (the default) the header is ignored.
    """
    peer = request.client.host if request.client and request.client.host else None
    nets = _trusted_proxies()
    peer_addr = _parse_ip(peer) if peer else None
    if not nets or peer_addr is None or not _is_trusted(peer_addr, nets):
        return peer or "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if not forwarded:
        return peer or "unknown"
    nearest = peer_addr
    for entry in reversed(forwarded.split(",")):
        addr = _parse_ip(entry)
        if addr is None:
            # Garbage cannot have come from a trusted hop; stop at the nearest
            # valid address rather than key the limit on attacker text.
            break
        if not _is_trusted(addr, nets):
            return str(addr)
        nearest = addr
    return str(nearest)


def login_account_rule(account: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:login:acct:{account.lower().strip()}",
        limit=settings.rate_limit_login_per_account,
        window_seconds=60,
    )


def login_ip_rule(ip: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:login:ip:{ip}",
        limit=settings.rate_limit_login_per_ip,
        window_seconds=60,
    )


def forgot_password_account_rule(account: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:forgot:acct:{account.lower().strip()}",
        limit=settings.rate_limit_forgot_per_account,
        window_seconds=3600,
    )


def forgot_password_ip_rule(ip: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:forgot:ip:{ip}",
        limit=settings.rate_limit_forgot_per_ip,
        window_seconds=3600,
    )


def reset_password_ip_rule(ip: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:reset:ip:{ip}",
        limit=settings.rate_limit_reset_per_ip,
        window_seconds=3600,
    )


def change_password_user_rule(user_id: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:change:user:{user_id}",
        limit=settings.rate_limit_change_password_per_user,
        window_seconds=3600,
    )


def scim_org_rule(token_fingerprint: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:scim:tok:{token_fingerprint}",
        limit=settings.rate_limit_scim_per_token,
        window_seconds=60,
    )


def principal_rule(principal: str) -> RateLimitRule:
    return RateLimitRule(
        key=f"rl:api:principal:{principal}",
        limit=settings.rate_limit_authenticated_per_principal,
        window_seconds=60,
    )


# Test helpers
def reset_memory_store_for_tests() -> None:
    global _memory, _redis_failed, _redis_client
    _memory = _MemoryStore()
    _redis_failed = False
    _redis_client = None
