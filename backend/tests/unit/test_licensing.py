"""Community edition and optional-plugin gate behaviour."""

import pytest
from fastapi import HTTPException

from app.core.edition import require_enterprise


def test_require_enterprise_blocks_community(monkeypatch):
    import app.core.edition as ed

    monkeypatch.setattr(ed.settings, "edition", "community")
    with pytest.raises(HTTPException) as ei:
        require_enterprise()
    assert ei.value.status_code == 403


def test_enterprise_setting_does_not_bypass_missing_commercial_plugin(monkeypatch):
    import app.core.edition as ed

    monkeypatch.setattr(ed.settings, "edition", "enterprise")
    with pytest.raises(HTTPException) as exc:
        require_enterprise()
    assert exc.value.status_code == 403
    assert "plugin" in str(exc.value.detail).lower()
