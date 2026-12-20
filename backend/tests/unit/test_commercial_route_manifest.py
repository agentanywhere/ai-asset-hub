"""The OSS Commercial-route manifest must match the optional plugin exactly."""
from __future__ import annotations

from collections.abc import Iterable
import importlib.util
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.commercial_routes import (
    COMMERCIAL_ROUTE_MANIFEST,
    RoutePair,
    register_commercial_route_stubs,
    registered_route_pairs,
)


MIN_COMMERCIAL_ROUTES = 85
LANDMARK_ROUTES: frozenset[RoutePair] = frozenset(
    {
        ("GET", "/api/v1/enterprise/organizations"),
        ("GET", "/api/v1/scim/v2/ServiceProviderConfig"),
        ("POST", "/api/v1/scim/v2/Users"),
        ("GET", "/api/v1/governance/legal-holds"),
        ("GET", "/api/v1/lineage/graph"),
        ("POST", "/api/v1/audit/prune"),
    }
)


def enumerate_plugin_routes() -> frozenset[RoutePair]:
    import aihub_commercial

    application = FastAPI()
    aihub_commercial.register(application, prefix="/api/v1")
    return registered_route_pairs(application)


def assert_manifest_matches_plugin(
    plugin_routes: Iterable[RoutePair],
    manifest: Iterable[RoutePair] = COMMERCIAL_ROUTE_MANIFEST,
) -> None:
    plugin_set = frozenset(plugin_routes)
    manifest_set = frozenset(manifest)

    assert len(plugin_set) >= MIN_COMMERCIAL_ROUTES, (
        "Anti-vacuous guard: expected at least "
        f"{MIN_COMMERCIAL_ROUTES} Commercial plugin routes, found {len(plugin_set)}"
    )
    missing_landmarks = LANDMARK_ROUTES.difference(plugin_set)
    assert not missing_landmarks, (
        "Anti-vacuous guard: Commercial plugin landmarks missing:\n"
        + "\n".join(f"  · {method} {path}" for method, path in sorted(missing_landmarks))
    )

    missing_stubs = plugin_set.difference(manifest_set)
    assert not missing_stubs, (
        "Commercial plugin routes missing from the OSS stub manifest:\n"
        + "\n".join(f"  · {method} {path}" for method, path in sorted(missing_stubs))
    )

    stale_stubs = manifest_set.difference(plugin_set)
    assert not stale_stubs, (
        "OSS stub manifest entries missing from the Commercial plugin:\n"
        + "\n".join(f"  · {method} {path}" for method, path in sorted(stale_stubs))
    )


def test_commercial_route_manifest_matches_plugin_bidirectionally() -> None:
    if importlib.util.find_spec("aihub_commercial") is None:
        pytest.skip("Commercial package is not installed; Community manifest seam is tested below")
    assert_manifest_matches_plugin(enumerate_plugin_routes())


def test_manifest_generates_documented_schema_stubs() -> None:
    application = FastAPI()
    register_commercial_route_stubs(application)

    assert registered_route_pairs(application) == COMMERCIAL_ROUTE_MANIFEST
    schema = application.openapi()
    documented_pairs = {
        (method.upper(), path)
        for path, path_item in schema["paths"].items()
        for method in path_item
        if method.upper() in {"DELETE", "GET", "PATCH", "POST", "PUT"}
    }
    assert documented_pairs == COMMERCIAL_ROUTE_MANIFEST
    for method, path in COMMERCIAL_ROUTE_MANIFEST:
        operation = schema["paths"][path][method.lower()]
        assert set(operation["responses"]) == {"403"}
        assert "Community Edition always returns HTTP 403" in operation["description"]


def test_every_community_stub_uses_the_existing_edition_refusal(monkeypatch) -> None:
    monkeypatch.setattr(settings, "edition", "community")
    application = FastAPI()
    register_commercial_route_stubs(application)
    client = TestClient(application)
    expected = {
        "detail": "This feature requires the Commercial Edition. See docs/EDITIONS.md."
    }

    for method, path in sorted(COMMERCIAL_ROUTE_MANIFEST):
        concrete_path = re.sub(r"\{[^}]+\}", "stub-value", path)
        response = client.request(method, concrete_path)
        assert response.status_code == 403, f"{method} {path}: {response.text}"
        assert response.json() == expected, f"{method} {path}: {response.text}"


def test_plugin_claims_prevent_duplicate_stub_registration() -> None:
    if importlib.util.find_spec("aihub_commercial") is None:
        pytest.skip("Commercial package is not installed; Community stub registration remains covered")
    import aihub_commercial

    application = FastAPI()
    aihub_commercial.register(application, prefix="/api/v1")
    plugin_routes = registered_route_pairs(application)

    register_commercial_route_stubs(application, claimed_routes=plugin_routes)

    assert registered_route_pairs(application) == plugin_routes
