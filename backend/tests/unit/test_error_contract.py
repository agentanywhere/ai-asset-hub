"""Unit tests for the problem-details error contract."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.api.errors import raise_problem, problem


class TestRaiseProblem:
    def test_raises_http_exception(self):
        with pytest.raises(HTTPException) as exc_info:
            raise_problem(status_code=404, code="asset.not_found", detail="Not found")
        assert exc_info.value.status_code == 404

    def test_detail_contains_code(self):
        with pytest.raises(HTTPException) as exc_info:
            raise_problem(status_code=400, code="asset.name_taken", detail="Name taken")
        body = exc_info.value.detail
        assert isinstance(body, dict)
        assert body["code"] == "asset.name_taken"

    def test_detail_contains_message(self):
        with pytest.raises(HTTPException) as exc_info:
            raise_problem(status_code=422, code="field.required", detail="Field is required")
        assert exc_info.value.detail["detail"] == "Field is required"

    def test_field_included_when_provided(self):
        with pytest.raises(HTTPException) as exc_info:
            raise_problem(
                status_code=400,
                code="asset.name_taken",
                detail="Name taken",
                field="name",
            )
        assert exc_info.value.detail["field"] == "name"

    def test_field_absent_when_not_provided(self):
        with pytest.raises(HTTPException) as exc_info:
            raise_problem(status_code=500, code="internal.error", detail="Oops")
        assert "field" not in exc_info.value.detail

    def test_custom_headers(self):
        with pytest.raises(HTTPException) as exc_info:
            raise_problem(
                status_code=429,
                code="rate.limit",
                detail="Too many requests",
                headers={"Retry-After": "60"},
            )
        assert exc_info.value.headers == {"Retry-After": "60"}

    def test_status_code_propagated(self):
        for code in [400, 401, 403, 404, 409, 422, 500]:
            with pytest.raises(HTTPException) as exc_info:
                raise_problem(status_code=code, code="test", detail="test")
            assert exc_info.value.status_code == code


class TestProblemFactory:
    def test_returns_exception_not_raises(self):
        exc = problem(status_code=404, code="not_found", detail="not found")
        assert isinstance(exc, HTTPException)
        assert exc.status_code == 404

    def test_detail_structure(self):
        exc = problem(status_code=400, code="bad.request", detail="bad", field="foo")
        assert exc.detail["code"] == "bad.request"
        assert exc.detail["field"] == "foo"
