"""Unit tests for the AI Asset Hub Python SDK client.

Uses pytest-httpx to mock HTTP calls without a live server.
"""
from __future__ import annotations

import json
from unittest.mock import patch

import httpx
import pytest

from ai_asset_hub import Client
from ai_asset_hub.models import (
    Application,
    Artifact,
    Dataset,
    Model,
    Module,
    Page,
    Prompt,
    Tool,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

BASE = "http://testserver"
KEY = "ahub_test"


@pytest.fixture()
def client() -> Client:
    return Client(base_url=BASE, api_key=KEY, max_retries=0)


def _page(items: list, total: int | None = None) -> dict:
    return {
        "items": items,
        "total": total if total is not None else len(items),
        "skip": 0,
        "limit": 50,
    }


# ---------------------------------------------------------------------------
# Retry transport
# ---------------------------------------------------------------------------

class TestRetryTransport:
    def test_no_retry_on_200(self, httpx_mock) -> None:
        httpx_mock.add_response(status_code=200, json={"ok": True})
        c = Client(base_url=BASE, api_key=KEY, max_retries=2)
        result = c._get("/models")
        assert result == {"ok": True}

    def test_retries_on_429(self, httpx_mock) -> None:
        httpx_mock.add_response(
            status_code=429,
            headers={"Retry-After": "0"},
            json={"detail": "rate limited"},
        )
        httpx_mock.add_response(
            status_code=429,
            headers={"Retry-After": "0"},
            json={"detail": "rate limited"},
        )
        httpx_mock.add_response(status_code=200, json={"items": [], "total": 0, "skip": 0, "limit": 50})
        c = Client(base_url=BASE, api_key=KEY, max_retries=2, backoff_factor=0.0)
        with patch("time.sleep"):
            result = c._get("/models")
        assert result["items"] == []

    def test_retries_on_503(self, httpx_mock) -> None:
        httpx_mock.add_response(status_code=503, json={"detail": "unavailable"})
        httpx_mock.add_response(status_code=200, json={"id": "x"})
        c = Client(base_url=BASE, api_key=KEY, max_retries=1, backoff_factor=0.0)
        with patch("time.sleep"):
            result = c._get("/models/x")
        assert result["id"] == "x"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class TestModels:
    def test_list_models_returns_page_dict(self, httpx_mock, client: Client) -> None:
        payload = _page([{"id": "m1", "name": "fraud-detector"}])
        httpx_mock.add_response(json=payload)
        result = client.list_models()
        assert result["total"] == 1
        assert result["items"][0]["id"] == "m1"

    def test_get_models_returns_items_list(self, httpx_mock, client: Client) -> None:
        payload = _page([{"id": "m1", "name": "fraud-detector"}])
        httpx_mock.add_response(json=payload)
        items = client.get_models()
        assert isinstance(items, list)
        assert items[0]["id"] == "m1"

    def test_get_model(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json={"id": "m1", "name": "fraud-detector"})
        m = client.get_model("m1")
        assert m["id"] == "m1"

    def test_create_model(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "m2", "name": "new-model"})
        m = client.create_model("new-model", owner="team-a")
        assert m["id"] == "m2"

    def test_update_model(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json={"id": "m1", "name": "updated"})
        result = client.update_model("m1", name="updated")
        assert result["name"] == "updated"

    def test_archive_model_sends_delete(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=204)
        client.archive_model("m1")
        req = httpx_mock.get_requests()[-1]
        assert req.method == "DELETE"
        assert "/models/m1" in str(req.url)

    def test_restore_model(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json={"id": "m1", "archived_at": None})
        result = client.restore_model("m1")
        assert result["archived_at"] is None

    def test_purge_model_sends_delete(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=204)
        client.purge_model("m1")
        req = httpx_mock.get_requests()[-1]
        assert "/models/m1/purge" in str(req.url)

    def test_list_model_versions(self, httpx_mock, client: Client) -> None:
        payload = _page([{"id": "v1", "version": "1.0"}])
        httpx_mock.add_response(json=payload)
        result = client.list_model_versions("m1")
        assert result["items"][0]["version"] == "1.0"

    def test_create_model_version(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "v2", "version": "2.0"})
        result = client.create_model_version("m1", "2.0", framework="pytorch")
        assert result["version"] == "2.0"

    def test_delete_model_version(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=204)
        client.delete_model_version("m1", "v1")
        req = httpx_mock.get_requests()[-1]
        assert req.method == "DELETE"

    def test_set_model_version_lifecycle(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json={"id": "v1", "lifecycle_status": "published"})
        result = client.set_model_version_lifecycle("m1", "v1", "published")
        assert result["lifecycle_status"] == "published"

    def test_iter_models_autopaginates(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(
            json={"items": [{"id": "m1"}], "total": 2, "skip": 0, "limit": 1}
        )
        httpx_mock.add_response(
            json={"items": [{"id": "m2"}], "total": 2, "skip": 1, "limit": 1}
        )
        items = list(client.iter_models(limit=1))
        assert len(items) == 2
        assert items[0]["id"] == "m1"
        assert items[1]["id"] == "m2"


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

class TestDataset:
    def test_list_datasets(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "d1"}]))
        result = client.list_datasets()
        assert result["items"][0]["id"] == "d1"

    def test_get_datasets_backward_compat(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "d1"}]))
        items = client.get_datasets()
        assert isinstance(items, list)

    def test_create_dataset(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "d2", "name": "training-data"})
        result = client.create_dataset("training-data")
        assert result["id"] == "d2"

    def test_archive_restore_dataset(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=204)
        client.archive_dataset("d1")
        httpx_mock.add_response(json={"id": "d1", "archived_at": None})
        result = client.restore_dataset("d1")
        assert result["archived_at"] is None


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

class TestPrompt:
    def test_list_prompts(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "p1"}]))
        result = client.list_prompts()
        assert result["items"][0]["id"] == "p1"

    def test_get_prompts_backward_compat(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "p1"}]))
        items = client.get_prompts()
        assert isinstance(items, list)

    def test_create_prompt_version(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(
            status_code=201,
            json={"id": "pv1", "version": "1.0", "template": "Hello {name}"},
        )
        result = client.create_prompt_version("p1", "1.0", template="Hello {name}")
        assert result["template"] == "Hello {name}"


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

class TestApplication:
    def test_list_applications(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "a1"}]))
        result = client.list_applications()
        assert result["items"][0]["id"] == "a1"

    def test_purge_application(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=204)
        client.purge_application("a1")


# ---------------------------------------------------------------------------
# Tool
# ---------------------------------------------------------------------------

class TestTool:
    def test_list_tools(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "t1", "type": "api"}]))
        result = client.list_tools()
        assert result["items"][0]["type"] == "api"

    def test_create_tool(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "t2", "name": "search-tool"})
        result = client.create_tool("search-tool", type="api")
        assert result["id"] == "t2"


# ---------------------------------------------------------------------------
# Artifact
# ---------------------------------------------------------------------------

class TestArtifact:
    def test_list_artifacts(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "ar1"}]))
        result = client.list_artifacts()
        assert result["items"][0]["id"] == "ar1"

    def test_get_artifacts_backward_compat(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "ar1"}]))
        items = client.get_artifacts()
        assert isinstance(items, list)

    def test_verify_artifact_content(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json={"verified": True, "checksum_ok": True})
        result = client.verify_artifact_content("ar1", "arv1")
        assert result["verified"] is True


# ---------------------------------------------------------------------------
# Module
# ---------------------------------------------------------------------------

class TestModule:
    def test_list_modules(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "mod1"}]))
        result = client.list_modules()
        assert result["items"][0]["id"] == "mod1"

    def test_get_modules_backward_compat(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([{"id": "mod1"}]))
        items = client.get_modules()
        assert isinstance(items, list)

    def test_publish_module_version(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(
            status_code=201,
            json={"id": "mv1", "version": "1.0.0", "publish_status": "pending_approval"},
        )
        result = client.publish_module_version("mod1", "1.0.0", changelog="Initial")
        assert result["publish_status"] == "pending_approval"

    def test_approve_module_version(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json={"id": "mv1", "publish_status": "approved"})
        result = client.approve_module_version("mod1", "mv1")
        assert result["publish_status"] == "approved"

    def test_reject_module_version(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json={"id": "mv1", "publish_status": "rejected"})
        result = client.reject_module_version("mod1", "mv1", reason="security issue")
        assert result["publish_status"] == "rejected"

    def test_archive_restore_module(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(status_code=204)
        client.archive_module("mod1")
        httpx_mock.add_response(json={"id": "mod1", "archived_at": None})
        result = client.restore_module("mod1")
        assert result["id"] == "mod1"


# ---------------------------------------------------------------------------
# Auth headers
# ---------------------------------------------------------------------------

class TestAuth:
    def test_api_key_header(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(json=_page([]))
        client.list_models()
        req = httpx_mock.get_requests()[-1]
        assert req.headers["x-api-key"] == KEY

    def test_bearer_token_after_login(self, httpx_mock) -> None:
        c = Client(base_url=BASE)
        httpx_mock.add_response(json={"access_token": "tok123"})
        c.login("admin@test.com", "pass")
        httpx_mock.add_response(json=_page([]))
        c.list_models()
        req = httpx_mock.get_requests()[-1]
        assert req.headers.get("authorization") == "Bearer tok123"


# ---------------------------------------------------------------------------
# Typed models
# ---------------------------------------------------------------------------

class TestTypedModels:
    def test_model_from_dict(self) -> None:
        d = {
            "id": "m1",
            "name": "fraud-detector",
            "owner": "team-a",
            "tags": ["ml", "finance"],
            "license": "Apache-2.0",
            "versions": [{"id": "v1", "version": "1.0", "framework": "pytorch"}],
        }
        m = Model.from_dict(d)
        assert m.id == "m1"
        assert m.tags == ["ml", "finance"]
        assert len(m.versions) == 1
        assert m.versions[0].framework == "pytorch"

    def test_page_from_dict(self) -> None:
        raw = {
            "items": [{"id": "m1", "name": "x"}],
            "total": 1,
            "skip": 0,
            "limit": 50,
        }
        page = Page.from_dict(raw, Model)
        assert page.total == 1
        assert isinstance(page.items[0], Model)

    def test_dataset_from_dict(self) -> None:
        d = {"id": "d1", "name": "ds", "versions": []}
        ds = Dataset.from_dict(d)
        assert ds.id == "d1"

    def test_artifact_from_dict(self) -> None:
        d = {"id": "a1", "name": "ar", "type": "report"}
        a = Artifact.from_dict(d)
        assert a.type == "report"

    def test_module_from_dict(self) -> None:
        d = {"id": "mod1", "name": "skill", "org_scope": "platform"}
        m = Module.from_dict(d)
        assert m.org_scope == "platform"


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

class TestSearch:
    def test_search(self, httpx_mock, client: Client) -> None:
        httpx_mock.add_response(
            json=[{"id": "m1", "asset_type": "model", "name": "fraud"}]
        )
        results = client.search(q="fraud", asset_type="model")
        assert results[0]["id"] == "m1"


# ---------------------------------------------------------------------------
# Context manager
# ---------------------------------------------------------------------------

class TestContextManager:
    def test_context_manager_closes_session(self, httpx_mock) -> None:
        httpx_mock.add_response(json=_page([]))
        with Client(base_url=BASE, api_key=KEY) as c:
            c.list_models()
        assert c._session is None or c._session.is_closed
