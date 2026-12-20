"""Unit tests for app.core.edition (community vs enterprise gate)."""
import pytest
from fastapi import HTTPException
from app.core import edition as ed
from app.core.edition import is_enterprise, require_enterprise


def test_is_enterprise_community(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "community")
    assert is_enterprise() is False


def test_is_enterprise_enterprise(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "enterprise")
    assert is_enterprise() is True


def test_require_enterprise_raises_when_community(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "community")
    with pytest.raises(HTTPException) as exc_info:
        require_enterprise()
    assert exc_info.value.status_code == 403


def test_require_enterprise_refuses_without_installed_plugin(monkeypatch):
    monkeypatch.setattr(ed.settings, "edition", "enterprise")
    with pytest.raises(HTTPException) as exc_info:
        require_enterprise()
    assert exc_info.value.status_code == 403
