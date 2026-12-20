"""Unit tests for SSRF URL guard (Phase 0.7)."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from app.core.url_guard import UrlGuardError, fetch_validated_url, validate_outbound_url


def test_https_public_allowed():
    with patch(
        "app.core.url_guard._resolve_host",
        return_value=[__import__("ipaddress").ip_address("93.184.216.34")],
    ):
        assert validate_outbound_url("https://example.com/meta.xml").startswith("https://")


def test_metadata_range_rejected():
    with pytest.raises(UrlGuardError, match="metadata|link-local|blocked"):
        validate_outbound_url("http://169.254.169.254/latest/meta-data/")


def test_loopback_rejected():
    with pytest.raises(UrlGuardError, match="loopback"):
        validate_outbound_url("http://127.0.0.1:8000/")


@pytest.mark.parametrize(
    "url",
    [
        "http://10.0.0.5/",
        "http://172.16.0.1/",
        "http://192.168.1.1/",
    ],
)
def test_private_ranges_rejected(url: str):
    with pytest.raises(UrlGuardError, match="private"):
        validate_outbound_url(url)


def test_ipv6_unique_local_rejected():
    with pytest.raises(UrlGuardError):
        validate_outbound_url("http://[fd00::1]/")


def test_file_scheme_rejected():
    with pytest.raises(UrlGuardError, match="scheme"):
        validate_outbound_url("file:///etc/passwd")


def test_gopher_scheme_rejected():
    with pytest.raises(UrlGuardError, match="scheme"):
        validate_outbound_url("gopher://x/")


def test_hostname_resolving_to_private_rejected():
    import ipaddress

    with patch(
        "app.core.url_guard._resolve_host",
        return_value=[ipaddress.ip_address("10.1.2.3")],
    ):
        with pytest.raises(UrlGuardError, match="private"):
            validate_outbound_url("http://evil.example/")


@pytest.mark.asyncio
async def test_redirect_to_private_rejected():
    import ipaddress
    import httpx

    public = [ipaddress.ip_address("93.184.216.34")]
    calls = {"n": 0}

    def resolve(host: str):
        calls["n"] += 1
        if host == "public.example":
            return public
        return [ipaddress.ip_address("10.0.0.9")]

    class FakeResponse:
        def __init__(self, status_code: int, headers: dict, content: bytes = b""):
            self.status_code = status_code
            self.headers = headers
            self.content = content

        @property
        def is_redirect(self) -> bool:
            return 300 <= self.status_code < 400

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, method, url, **kwargs):
            if "public.example" in str(url):
                return FakeResponse(302, {"location": "http://10.0.0.9/secret"})
            return FakeResponse(200, {}, b"ok")

    with patch("app.core.url_guard._resolve_host", side_effect=resolve):
        with patch("app.core.url_guard.httpx.AsyncClient", FakeClient):
            with pytest.raises(UrlGuardError):
                await fetch_validated_url("http://public.example/start")


@pytest.mark.asyncio
async def test_response_size_cap_aborts():
    import ipaddress

    class FakeResponse:
        status_code = 200
        headers = {}
        content = b"x" * (5 * 1024 * 1024 + 10)
        is_redirect = False

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, *a, **k):
            return FakeResponse()

    with patch(
        "app.core.url_guard._resolve_host",
        return_value=[ipaddress.ip_address("93.184.216.34")],
    ):
        with patch("app.core.url_guard.httpx.AsyncClient", FakeClient):
            with pytest.raises(UrlGuardError, match="size"):
                await fetch_validated_url("https://example.com/big")


@pytest.mark.asyncio
async def test_connect_timeout_aborts():
    import ipaddress
    import httpx

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, *a, **k):
            raise httpx.ConnectTimeout("connect timed out")

    with patch(
        "app.core.url_guard._resolve_host",
        return_value=[ipaddress.ip_address("93.184.216.34")],
    ):
        with patch("app.core.url_guard.httpx.AsyncClient", FakeClient):
            with pytest.raises(httpx.ConnectTimeout):
                await fetch_validated_url("https://example.com/slow")


def test_allow_private_true_permits_rfc1918():
    assert validate_outbound_url("http://10.0.0.5/internal", allow_private=True)


def test_empty_url_rejected():
    with pytest.raises(UrlGuardError, match="required"):
        validate_outbound_url("")


def test_missing_hostname_rejected():
    with pytest.raises(UrlGuardError, match="hostname"):
        validate_outbound_url("https:///nohost")


def test_multicast_rejected():
    with pytest.raises(UrlGuardError, match="multicast"):
        validate_outbound_url("http://224.0.0.1/")


def test_unspecified_rejected():
    with pytest.raises(UrlGuardError, match="unspecified"):
        validate_outbound_url("http://0.0.0.0/")


def test_link_local_rejected():
    with pytest.raises(UrlGuardError, match="link-local"):
        validate_outbound_url("http://169.254.1.1/")


def test_allow_private_permits_rfc1918():
    assert validate_outbound_url("http://10.0.0.5/", allow_private=True).startswith("http://")


def test_dns_failure_rejected():
    import socket

    with patch("app.core.url_guard.socket.getaddrinfo", side_effect=socket.gaierror(8, "name")):
        with pytest.raises(UrlGuardError, match="DNS"):
            validate_outbound_url("http://does-not-resolve.invalid/")


def test_no_addresses_resolved():
    with patch("app.core.url_guard.socket.getaddrinfo", return_value=[]):
        with pytest.raises(UrlGuardError, match="No addresses"):
            validate_outbound_url("http://empty.example/")


@pytest.mark.asyncio
async def test_redirect_without_location_rejected():
    import ipaddress
    import httpx

    public = [ipaddress.ip_address("93.184.216.34")]

    class FakeResp:
        is_redirect = True
        headers = {}
        content = b""

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, *a, **k):
            return FakeResp()

    with patch("app.core.url_guard._resolve_host", return_value=public), patch(
        "app.core.url_guard.httpx.AsyncClient", return_value=FakeClient()
    ):
        with pytest.raises(UrlGuardError, match="Location"):
            await fetch_validated_url("https://public.example/start")


@pytest.mark.asyncio
async def test_response_size_cap_rejected():
    import ipaddress

    public = [ipaddress.ip_address("93.184.216.34")]

    class FakeResp:
        is_redirect = False
        headers = {}
        content = b"x" * 100

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, *a, **k):
            return FakeResp()

    with patch("app.core.url_guard._resolve_host", return_value=public), patch(
        "app.core.url_guard.httpx.AsyncClient", return_value=FakeClient()
    ):
        with pytest.raises(UrlGuardError, match="size cap"):
            await fetch_validated_url("https://public.example/big", max_bytes=10)


def test_reserved_ipv4_rejected():
    # 240.0.0.1 is reserved in many IP stacks
    with pytest.raises(UrlGuardError):
        validate_outbound_url("http://240.0.0.1/")


def test_ipv4_mapped_ipv6_loopback_rejected():
    with pytest.raises(UrlGuardError):
        validate_outbound_url("http://[::ffff:127.0.0.1]/")


def test_duplicate_dns_addresses_deduped():
    import ipaddress
    import socket

    dup = ("93.184.216.34", 0)
    infos = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", dup),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", dup),
    ]
    with patch("app.core.url_guard.socket.getaddrinfo", return_value=infos):
        assert validate_outbound_url("http://dup.example/").startswith("http://")


@pytest.mark.asyncio
async def test_too_many_redirects_rejected():
    import ipaddress

    public = [ipaddress.ip_address("93.184.216.34")]
    n = {"i": 0}

    class FakeResp:
        is_redirect = True
        headers = {"location": "https://public.example/next"}
        content = b""

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, *a, **k):
            n["i"] += 1
            return FakeResp()

    with patch("app.core.url_guard._resolve_host", return_value=public), patch(
        "app.core.url_guard.httpx.AsyncClient", return_value=FakeClient()
    ):
        with pytest.raises(UrlGuardError, match="redirect"):
            await fetch_validated_url("https://public.example/start", max_redirects=2)


def test_site_local_ipv6_rejected_when_private_disallowed():
    import ipaddress

    # fec0:: is deprecated site-local; may map to is_private/is_site_local
    with patch(
        "app.core.url_guard._resolve_host",
        return_value=[ipaddress.ip_address("fec0::1")],
    ):
        with pytest.raises(UrlGuardError):
            validate_outbound_url("http://site.local.example/")
