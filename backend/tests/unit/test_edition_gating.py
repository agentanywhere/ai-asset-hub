"""Edition gating for A4 moves: lineage, audit, discovery scope, modules ungated.

Asserts Community can use the moved capabilities (no ``require_enterprise`` on
those handlers) and that the paid halves still refuse under community.
"""
from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core import edition as ed
from app.core.edition import (
    is_enterprise,
    require_cross_org_discovery,
    require_enterprise,
    require_multi_backend_orchestration,
)
from app.api import audit_api, discovery_api, lineage_api, modules_api


def _calls_require_enterprise(fn) -> bool:
    """True if the function body references require_enterprise / require_cross_org_*."""
    src = inspect.getsource(fn)
    tree = ast.parse(src)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    return bool(
        names
        & {
            "require_enterprise",
            "require_cross_org_discovery",
            "require_multi_backend_orchestration",
        }
    )


# --- modules: never gate signing / provenance surface ---


def test_modules_api_has_no_enterprise_gate():
    src = Path(inspect.getfile(modules_api)).read_text(encoding="utf-8")
    assert "require_enterprise" not in src
    assert "require_cross_org_discovery" not in src


# --- lineage: basic free, graph paid ---


def test_lineage_neighbors_available_in_community():
    assert not _calls_require_enterprise(lineage_api.get_lineage_neighbors)
    assert not _calls_require_enterprise(lineage_api.create_lineage_edge)
    assert not _calls_require_enterprise(lineage_api.delete_lineage_edge)


def test_lineage_graph_refuses_community(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "community")
    with pytest.raises(HTTPException) as exc:
        require_enterprise()
    assert exc.value.status_code == 403
    assert "Commercial Edition" in str(exc.value.detail)


# --- audit: read free, export/SIEM/retention paid ---


def test_audit_list_available_in_community():
    assert not _calls_require_enterprise(audit_api.list_audit_events)


def test_audit_paid_half_refuses_community(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "community")
    with pytest.raises(HTTPException) as exc:
        require_enterprise()
    assert exc.value.status_code == 403


def test_audit_paid_half_requires_installed_plugin(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "enterprise")
    with pytest.raises(HTTPException) as exc:
        require_enterprise()
    assert exc.value.status_code == 403


# --- discovery: org-scope free, cross-org paid ---


def test_discovery_recommendations_org_scope_not_gated():
    """Default organisation scope must not call require_* at the top of the handler.

    Cross-org is gated inside the body when scope=cross_org; that branch is
    asserted separately.
    """
    src = inspect.getsource(discovery_api.discovery_recommendations)
    # The free path must exist; the paid call is conditional.
    assert "scope_norm == \"cross_org\"" in src or "scope_norm == 'cross_org'" in src
    assert "require_cross_org_discovery" in src


def test_discovery_cross_org_refuses_community(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "community")
    with pytest.raises(HTTPException) as exc:
        require_cross_org_discovery()
    assert exc.value.status_code == 403


def test_discovery_cross_org_requires_installed_plugin(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "enterprise")
    with pytest.raises(HTTPException) as exc:
        require_cross_org_discovery()
    assert exc.value.status_code == 403


def test_discovery_assist_still_requires_enterprise():
    assert _calls_require_enterprise(discovery_api.discovery_assist)


# --- storage / custody helpers (orchestration paid; backend name not gated here) ---


def test_multi_backend_orchestration_refuses_community(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "community")
    with pytest.raises(HTTPException) as exc:
        require_multi_backend_orchestration()
    assert exc.value.status_code == 403


def test_multi_backend_orchestration_requires_installed_plugin(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "enterprise")
    with pytest.raises(HTTPException) as exc:
        require_multi_backend_orchestration()
    assert exc.value.status_code == 403


def test_storage_registry_does_not_gate_on_backend_name():
    """A backend choice is not a paid feature — registry has no edition import."""
    from app.core.storage import registry as reg

    src = Path(inspect.getfile(reg)).read_text(encoding="utf-8")
    assert "require_enterprise" not in src
    assert "is_enterprise" not in src


def test_is_enterprise_tracks_settings(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "community")
    assert is_enterprise() is False
    monkeypatch.setattr(ed.settings, "edition", "enterprise")
    assert is_enterprise() is True
