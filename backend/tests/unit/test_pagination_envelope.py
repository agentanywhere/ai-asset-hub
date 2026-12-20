"""Unit tests for the Page envelope and _envelope_response helper."""
from __future__ import annotations

import pytest
import logging
from unittest.mock import MagicMock

from app.api._asset_router import _envelope_response
from app.schemas.common import Page


class TestPageSchema:
    def test_page_fields(self):
        p = Page(items=[1, 2, 3], total=10, skip=0, limit=5)
        assert p.items == [1, 2, 3]
        assert p.total == 10
        assert p.skip == 0
        assert p.limit == 5

    def test_page_serialises(self):
        p = Page(items=["a"], total=1, skip=0, limit=50)
        d = p.model_dump()
        assert d["items"] == ["a"]
        assert d["total"] == 1

    def test_page_defaults(self):
        p = Page(items=[], total=0)
        assert p.skip == 0
        assert p.limit == 50


class TestEnvelopeResponse:
    def _mock_request(self, path: str = "/test"):
        req = MagicMock()
        req.method = "GET"
        req.url.path = path
        return req

    def test_envelope_true_returns_page(self):
        req = self._mock_request()
        result = _envelope_response(
            [1, 2], total=5, skip=0, limit=50, envelope=True, request=req
        )
        assert isinstance(result, Page)
        assert result.items == [1, 2]
        assert result.total == 5

    def test_envelope_false_returns_list(self, caplog):
        req = self._mock_request()
        with caplog.at_level(logging.WARNING):
            result = _envelope_response(
                [1, 2], total=5, skip=0, limit=50, envelope=False, request=req
            )
        assert result == [1, 2]
        assert "envelope=false" in caplog.text.lower() or "deprecated" in caplog.text.lower()

    def test_envelope_false_logs_deprecation_warning(self, caplog):
        req = self._mock_request("/models")
        with caplog.at_level(logging.WARNING):
            _envelope_response([], total=0, skip=0, limit=50, envelope=False, request=req)
        assert any("deprecated" in r.message.lower() for r in caplog.records)

    def test_envelope_true_skip_limit_preserved(self):
        req = self._mock_request()
        result = _envelope_response(
            [], total=100, skip=10, limit=25, envelope=True, request=req
        )
        assert isinstance(result, Page)
        assert result.skip == 10
        assert result.limit == 25
        assert result.total == 100
