"""The OSS application must not require the optional Commercial plugin."""
from __future__ import annotations

import json
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]


def _openapi_paths(*, plugin_present: bool) -> set[str]:
    blocker = ""
    if not plugin_present:
        blocker = """
import importlib.abc
import sys

class _BlockCommercialPlugin(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "aihub_commercial" or fullname.startswith("aihub_commercial."):
            raise ModuleNotFoundError(
                f"No module named {fullname!r}",
                name=fullname,
            )
        return None

sys.meta_path.insert(0, _BlockCommercialPlugin())
"""
    script = (
        blocker
        + """
import json
from app.main import app
print(json.dumps(sorted(app.openapi()["paths"])))
"""
    )
    env = {
        **os.environ,
        "EDITION": "enterprise",
        "TESTING": "true",
        "ALLOW_INSECURE_DEFAULTS": "true",
        "LICENSE_ENFORCEMENT": "false",
        "PYTHONPATH": str(BACKEND),
    }
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return set(json.loads(result.stdout.strip().splitlines()[-1]))


def _community_statuses_without_plugin() -> dict[str, dict[str, object]]:
    script = """
import importlib.abc
import json
import sys
from fastapi.testclient import TestClient

class _BlockCommercialPlugin(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "aihub_commercial" or fullname.startswith("aihub_commercial."):
            raise ModuleNotFoundError(
                f"No module named {fullname!r}",
                name=fullname,
            )
        return None

sys.meta_path.insert(0, _BlockCommercialPlugin())
from app.main import app

client = TestClient(app)
paths = (
    "/api/v1/edition",
    "/api/v1/lineage/graph",
    "/api/v1/experiments/runs",
)
print(json.dumps({
    path: {
        "status": response.status_code,
        "body": response.json(),
    }
    for path in paths
    for response in (client.get(path),)
}))
"""
    env = {
        **os.environ,
        "EDITION": "community",
        "TESTING": "true",
        "ALLOW_INSECURE_DEFAULTS": "true",
        "LICENSE_ENFORCEMENT": "false",
        "PYTHONPATH": str(BACKEND),
    }
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_core_boots_without_commercial_plugin_and_documents_paid_stubs() -> None:
    paths = _openapi_paths(plugin_present=False)

    # Community surface remains available.
    assert "/api/v1/models" in paths
    assert "/api/v1/audit/events" in paths
    assert "/api/v1/lineage/neighbors" in paths
    assert "/api/v1/lineage/edges" in paths

    # Public stubs advertise the Community 403 contract without loading the plugin.
    assert "/api/v1/enterprise/organizations" in paths
    assert "/api/v1/governance/legal-holds" in paths
    assert "/api/v1/audit/export/pdf" in paths
    assert "/api/v1/lineage/graph" in paths


def test_core_without_commercial_plugin_serves_community_and_stubs_paid_routes() -> None:
    responses = _community_statuses_without_plugin()
    expected_refusal = {
        "detail": "This feature requires the Commercial Edition. See docs/EDITIONS.md."
    }

    assert responses["/api/v1/edition"]["status"] == 200
    assert responses["/api/v1/edition"]["body"]["edition"] == "community"
    for path in ("/api/v1/lineage/graph", "/api/v1/experiments/runs"):
        assert responses[path] == {
            "status": 403,
            "body": expected_refusal,
        }


def test_commercial_plugin_registers_paid_routes_when_present_and_licensed() -> None:
    if importlib.util.find_spec("aihub_commercial") is None:
        pytest.skip("Commercial package is not installed; plugin-absence seams remain asserted")
    paths = _openapi_paths(plugin_present=True)

    assert "/api/v1/models" in paths
    assert "/api/v1/enterprise/organizations" in paths
    assert "/api/v1/governance/legal-holds" in paths
    assert "/api/v1/audit/export/pdf" in paths
    assert "/api/v1/lineage/graph" in paths
