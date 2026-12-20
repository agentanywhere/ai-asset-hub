"""client_ip believes X-Forwarded-For only from TRUSTED_PROXIES (S2).

Before this fix the first X-Forwarded-For entry was used whatever the peer, so
any client could pick the address the per-IP login limit counted against.
"""
from __future__ import annotations

import pytest
from starlette.requests import Request

from app.core import rate_limit
from app.core.rate_limit import client_ip


def _req(peer: str | None, xff: str | None = None) -> Request:
    headers = []
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode()))
    scope = {"type": "http", "method": "GET", "path": "/", "headers": headers}
    if peer is not None:
        scope["client"] = (peer, 54321)
    return Request(scope)


@pytest.fixture
def trusted(monkeypatch):
    def _set(value: str) -> None:
        monkeypatch.setattr(rate_limit.settings, "trusted_proxies", value)

    _set("")
    return _set


def test_default_ignores_forwarded_header(trusted):
    assert client_ip(_req("203.0.113.9", "1.2.3.4")) == "203.0.113.9"


def test_spoofed_header_cannot_rotate_the_limit_key(trusted):
    keys = {client_ip(_req("203.0.113.9", f"10.0.0.{i}")) for i in range(5)}
    assert keys == {"203.0.113.9"}


def test_untrusted_peer_header_ignored_even_when_proxies_configured(trusted):
    trusted("10.0.0.0/8")
    assert client_ip(_req("203.0.113.9", "1.2.3.4")) == "203.0.113.9"


def test_trusted_peer_reads_from_the_right(trusted):
    trusted("10.0.0.0/8")
    # Client sent a forged "1.2.3.4"; the proxy appended the real client 198.51.100.7.
    assert client_ip(_req("10.1.2.3", "1.2.3.4, 198.51.100.7")) == "198.51.100.7"


def test_chain_of_trusted_proxies_is_skipped(trusted):
    trusted("10.0.0.0/8, 192.168.1.10")
    xff = "1.2.3.4, 198.51.100.7, 192.168.1.10, 10.9.9.9"
    assert client_ip(_req("10.1.2.3", xff)) == "198.51.100.7"


def test_overwriting_proxy_still_works(trusted):
    trusted("10.0.0.5")
    assert client_ip(_req("10.0.0.5", "198.51.100.7")) == "198.51.100.7"


def test_trusted_peer_without_header_uses_peer(trusted):
    trusted("10.0.0.0/8")
    assert client_ip(_req("10.1.2.3")) == "10.1.2.3"


def test_garbage_entry_falls_back_to_nearest_valid_hop(trusted):
    trusted("10.0.0.0/8")
    assert client_ip(_req("10.1.2.3", "not-an-ip")) == "10.1.2.3"


def test_ipv6_and_ports(trusted):
    trusted("2001:db8::/32")
    assert client_ip(_req("2001:db8::1", "198.51.100.7:4711")) == "198.51.100.7"
    assert client_ip(_req("2001:db8::1", "[2001:db9::5]:443")) == "2001:db9::5"


def test_invalid_trusted_entry_is_ignored(trusted):
    trusted("nonsense, 10.0.0.0/8")
    assert client_ip(_req("10.1.2.3", "198.51.100.7")) == "198.51.100.7"


def test_no_peer_is_unknown(trusted):
    assert client_ip(_req(None, "1.2.3.4")) == "unknown"
