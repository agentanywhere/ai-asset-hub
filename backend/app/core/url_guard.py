"""Outbound URL validation and safe fetch (Phase 0.7 SSRF guard).

Validate scheme and resolved addresses before any outbound HTTP. Reused by
SAML/OIDC metadata fetch, webhooks, and (later) external content URIs.
"""
from __future__ import annotations

import ipaddress
import logging
import socket
from dataclasses import dataclass
from typing import Collection
from urllib.parse import urlparse

import httpx

log = logging.getLogger(__name__)

DEFAULT_ALLOWED_SCHEMES = frozenset({"http", "https"})
DEFAULT_CONNECT_TIMEOUT = 5.0
DEFAULT_READ_TIMEOUT = 25.0
DEFAULT_MAX_BYTES = 5 * 1024 * 1024  # 5 MiB


class UrlGuardError(ValueError):
    """Raised when a URL fails SSRF / policy checks."""


@dataclass(frozen=True)
class UrlGuardPolicy:
    allowed_schemes: Collection[str] = DEFAULT_ALLOWED_SCHEMES
    allow_private: bool = False
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT
    read_timeout: float = DEFAULT_READ_TIMEOUT
    max_bytes: int = DEFAULT_MAX_BYTES
    max_redirects: int = 5


def _is_blocked_ip(addr: ipaddress.IPv4Address | ipaddress.IPv6Address, *, allow_private: bool) -> str | None:
    # Cloud metadata / common IMDS — named explicitly before generic link-local
    if addr == ipaddress.ip_address("169.254.169.254"):
        return "metadata"
    if addr.is_loopback:
        return "loopback"
    if addr.is_link_local:
        return "link-local"
    if addr.is_multicast:
        return "multicast"
    if addr.is_reserved:
        return "reserved"
    if addr.is_unspecified:
        return "unspecified"
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return _is_blocked_ip(addr.ipv4_mapped, allow_private=allow_private)
    if not allow_private:
        if addr.is_private:
            return "private"
        if isinstance(addr, ipaddress.IPv6Address) and getattr(addr, "is_site_local", False):
            return "private"
    return None


def _resolve_host(hostname: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UrlGuardError(f"DNS resolution failed for host {hostname!r}: {e}") from e
    addrs: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    seen: set[str] = set()
    for info in infos:
        raw = info[4][0]
        if raw in seen:
            continue
        seen.add(raw)
        addrs.append(ipaddress.ip_address(raw))
    if not addrs:
        raise UrlGuardError(f"No addresses resolved for host {hostname!r}")
    return addrs


def validate_outbound_url(
    url: str,
    *,
    allowed_schemes: Collection[str] | None = None,
    allow_private: bool = False,
) -> str:
    """
    Validate ``url`` for outbound use. Returns the normalised URL string.

    Performs scheme allow-listing and DNS resolution with rejection of private,
    loopback, link-local and cloud-metadata ranges unless ``allow_private`` is True.
    """
    if not url or not str(url).strip():
        raise UrlGuardError("URL is required")
    raw = str(url).strip()
    parsed = urlparse(raw)
    schemes = frozenset(s.lower() for s in (allowed_schemes or DEFAULT_ALLOWED_SCHEMES))
    scheme = (parsed.scheme or "").lower()
    if scheme not in schemes:
        raise UrlGuardError(f"URL scheme {scheme!r} is not allowed (allowed: {sorted(schemes)})")
    hostname = parsed.hostname
    if not hostname:
        raise UrlGuardError("URL must include a hostname")
    # Literal IP in the host
    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        literal = None
    if literal is not None:
        reason = _is_blocked_ip(literal, allow_private=allow_private)
        if reason:
            raise UrlGuardError(f"URL host address is blocked ({reason})")
        return raw

    for addr in _resolve_host(hostname):
        reason = _is_blocked_ip(addr, allow_private=allow_private)
        if reason:
            raise UrlGuardError(
                f"URL host {hostname!r} resolves to blocked address {addr} ({reason})"
            )
    return raw


async def fetch_validated_url(
    url: str,
    *,
    method: str = "GET",
    allowed_schemes: Collection[str] | None = None,
    allow_private: bool = False,
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    read_timeout: float = DEFAULT_READ_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_redirects: int = 5,
    headers: dict[str, str] | None = None,
    content: bytes | None = None,
) -> httpx.Response:
    """
    Fetch ``url`` after validation. Redirects are not followed automatically;
    each Location hop is revalidated (up to ``max_redirects``).
    """
    policy = UrlGuardPolicy(
        allowed_schemes=allowed_schemes or DEFAULT_ALLOWED_SCHEMES,
        allow_private=allow_private,
        connect_timeout=connect_timeout,
        read_timeout=read_timeout,
        max_bytes=max_bytes,
        max_redirects=max_redirects,
    )
    current = validate_outbound_url(
        url, allowed_schemes=policy.allowed_schemes, allow_private=policy.allow_private
    )
    timeout = httpx.Timeout(policy.read_timeout, connect=policy.connect_timeout)
    redirects = 0
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        while True:
            response = await client.request(
                method.upper(),
                current,
                headers=headers,
                content=content,
            )
            if response.is_redirect:
                redirects += 1
                if redirects > policy.max_redirects:
                    raise UrlGuardError("Too many redirects")
                location = response.headers.get("location")
                if not location:
                    raise UrlGuardError("Redirect without Location header")
                # Resolve relative redirects against current URL
                current = str(httpx.URL(current).join(location))
                current = validate_outbound_url(
                    current,
                    allowed_schemes=policy.allowed_schemes,
                    allow_private=policy.allow_private,
                )
                continue

            # Stream-size guard for completed response body
            body = response.content
            if len(body) > policy.max_bytes:
                raise UrlGuardError(
                    f"Response exceeds size cap of {policy.max_bytes} bytes"
                )
            return response
