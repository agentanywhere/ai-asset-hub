"""Deployment version and edition signals exposed by the API."""
import json

import httpx
import pytest
from starlette.requests import Request

from app.core.config import settings
from app.main import EDITION_HEADER, app


async def _get(path: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


@pytest.mark.asyncio
async def test_health_reports_version_edition_and_header():
    response = await _get("/api/health")

    assert response.status_code == 200
    assert response.json()["version"] == settings.app_version
    assert response.json()["edition"] == settings.edition
    assert response.headers[EDITION_HEADER] == settings.edition


@pytest.mark.asyncio
async def test_openapi_info_reports_version_edition_and_header():
    response = await _get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["version"] == settings.app_version
    assert response.json()["info"]["x-aihub-edition"] == settings.edition
    assert response.headers[EDITION_HEADER] == settings.edition


@pytest.mark.asyncio
async def test_edition_header_is_present_on_error_responses():
    response = await _get("/not-a-real-route")

    assert response.status_code == 404
    assert response.headers[EDITION_HEADER] == settings.edition


@pytest.mark.asyncio
async def test_unhandled_error_response_retains_edition_without_leaking_details():
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    handler = app.exception_handlers[Exception]

    response = await handler(request, RuntimeError("secret failure detail"))

    assert response.status_code == 500
    assert response.headers[EDITION_HEADER] == settings.edition
    assert json.loads(response.body) == {"detail": "Internal server error"}
