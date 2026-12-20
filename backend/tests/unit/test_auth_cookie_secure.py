"""The auth cookie is Secure except on plain-http local deployments."""
import pytest

from app.api import auth_api
from app.core.config import settings


@pytest.mark.parametrize(
    "debug, frontend, api, expected",
    [
        (False, "http://localhost:9000", "http://localhost:9001", False),  # local compose, reached by LAN IP
        (True, "https://hub.example.com", "https://hub.example.com", False),  # debug always relaxed
        (False, "https://hub.example.com", "https://hub.example.com", True),
        (False, "http://hub.internal", "http://hub.internal", True),  # production-shaped host
        (False, "https://localhost:9000", "http://localhost:9001", True),  # https frontend
    ],
)
def test_auth_cookie_secure(monkeypatch, debug, frontend, api, expected):
    monkeypatch.setattr(settings, "debug", debug)
    monkeypatch.setattr(settings, "frontend_base_url", frontend)
    monkeypatch.setattr(settings, "api_public_url", api)
    assert auth_api._auth_cookie_secure() is expected
