"""Integration tests: SDK client against a live AI Asset Hub stack.

These tests require a running hub (``make up`` or ``make up-db``) and valid
credentials. They are skipped automatically when ``AHUB_API_KEY`` is not set in
the environment, so they never block the unit-test suite.

Run in isolation::

    export AHUB_BASE_URL=http://localhost:9001
    export AHUB_API_KEY=ahub_...
    pytest backend/tests/integration/test_sdk_against_live_api.py -v

"""
from __future__ import annotations

import os
import uuid

import pytest

try:
    from ai_asset_hub import Client
    from ai_asset_hub.models import Model, Page
    _SDK_AVAILABLE = True
except ImportError:
    _SDK_AVAILABLE = False

_SKIP_REASON = (
    "Set AHUB_API_KEY (and optionally AHUB_BASE_URL) to run SDK live integration tests"
)


def _skip_unless_configured() -> None:
    if not _SDK_AVAILABLE:
        pytest.skip("ai-asset-hub SDK not installed")
    if not os.environ.get("AHUB_API_KEY"):
        pytest.skip(_SKIP_REASON)


@pytest.fixture(scope="module")
def live_client() -> "Client":
    _skip_unless_configured()
    return Client(
        base_url=os.environ.get("AHUB_BASE_URL", "http://localhost:9001"),
        api_key=os.environ["AHUB_API_KEY"],
        max_retries=1,
    )


@pytest.fixture(scope="module")
def unique_suffix() -> str:
    return uuid.uuid4().hex[:8]


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

class TestHealth:
    def test_health_endpoint_reachable(self, live_client: "Client") -> None:
        import httpx
        r = httpx.get(f"{live_client.base}/health", timeout=5)
        assert r.status_code in (200, 404), f"Unexpected status: {r.status_code}"


# ---------------------------------------------------------------------------
# Model lifecycle: create, list, version, lifecycle, archive, purge
# ---------------------------------------------------------------------------

class TestModelLifecycle:
    def test_create_list_get_model(
        self, live_client: "Client", unique_suffix: str
    ) -> None:
        name = f"sdk-test-model-{unique_suffix}"
        created = live_client.create_model(
            name,
            description="Created by SDK integration test",
            owner="sdk-test",
            tags=["sdk-test"],
        )
        model_id = created["id"]
        assert created["name"] == name

        fetched = live_client.get_model(model_id)
        assert fetched["id"] == model_id

        page = live_client.list_models(q="sdk-test", limit=10)
        ids = [i["id"] for i in page.get("items", [])]
        assert model_id in ids

        typed_page = Page.from_dict(page, Model)
        assert any(m.id == model_id for m in typed_page.items)

    def test_iter_models_paginates(self, live_client: "Client") -> None:
        items = list(live_client.iter_models(limit=2))
        assert isinstance(items, list)

    def test_model_version_lifecycle(
        self, live_client: "Client", unique_suffix: str
    ) -> None:
        name = f"sdk-ver-test-{unique_suffix}"
        model = live_client.create_model(name, owner="sdk-test")
        model_id = model["id"]

        ver = live_client.create_model_version(model_id, "1.0.0", framework="pytorch")
        version_id = ver["id"]
        assert ver["version"] == "1.0.0"

        fetched_ver = live_client.get_model_version(model_id, version_id)
        assert fetched_ver["lifecycle_status"] == "draft"

        promoted = live_client.set_model_version_lifecycle(model_id, version_id, "published")
        assert promoted["lifecycle_status"] == "published"

        ver_page = live_client.list_model_versions(model_id)
        vids = [v["id"] for v in ver_page.get("items", [])]
        assert version_id in vids

    def test_archive_restore_model(
        self, live_client: "Client", unique_suffix: str
    ) -> None:
        name = f"sdk-archive-{unique_suffix}"
        model = live_client.create_model(name, owner="sdk-test")
        model_id = model["id"]

        live_client.archive_model(model_id, reason="integration-test")
        restored = live_client.restore_model(model_id)
        assert restored["archived_at"] is None


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

class TestDatasetLifecycle:
    def test_dataset_crud(self, live_client: "Client", unique_suffix: str) -> None:
        name = f"sdk-ds-{unique_suffix}"
        ds = live_client.create_dataset(name, description="SDK test dataset")
        assert ds["name"] == name

        page = live_client.list_datasets(q="sdk-ds")
        assert any(i["id"] == ds["id"] for i in page.get("items", []))

        updated = live_client.update_dataset(ds["id"], description="updated by SDK")
        assert updated["description"] == "updated by SDK"


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

class TestPromptLifecycle:
    def test_prompt_create_version(
        self, live_client: "Client", unique_suffix: str
    ) -> None:
        name = f"sdk-prompt-{unique_suffix}"
        prompt = live_client.create_prompt(name, description="SDK test prompt")
        pid = prompt["id"]

        ver = live_client.create_prompt_version(pid, "1.0", template="Hello {{name}}")
        assert ver["version"] == "1.0"

        ver_page = live_client.list_prompt_versions(pid)
        assert any(v["id"] == ver["id"] for v in ver_page.get("items", []))


# ---------------------------------------------------------------------------
# Module workflow
# ---------------------------------------------------------------------------

class TestModuleWorkflow:
    def test_create_and_publish_module_version(
        self, live_client: "Client", unique_suffix: str
    ) -> None:
        name = f"sdk-module-{unique_suffix}"
        module = live_client.create_module(
            name, description="SDK test module", org_scope="sdk-test"
        )
        mid = module["id"]

        ver = live_client.publish_module_version(mid, "1.0.0", changelog="Initial")
        assert ver["version"] == "1.0.0"
        assert ver["publish_status"] == "pending_approval"
