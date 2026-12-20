"""Unit tests for the ahub CLI.

Uses pytest-httpx for HTTP mocking and the Click test runner pattern
(via direct argument passing to ``main()``).
"""
from __future__ import annotations

import json
import sys
from io import StringIO
from unittest.mock import patch

import pytest

from ai_asset_hub.cli import main


BASE = "http://testserver"
KEY = "ahub_test"
_GLOBAL = ["--base-url", BASE, "--api-key", KEY]


def _page(items: list, total: int | None = None) -> dict:
    return {
        "items": items,
        "total": total if total is not None else len(items),
        "skip": 0,
        "limit": 50,
    }


# ---------------------------------------------------------------------------
# List commands
# ---------------------------------------------------------------------------

class TestListCommands:
    @pytest.mark.parametrize("resource", [
        "model", "dataset", "prompt", "application", "tool", "artifact", "module",
    ])
    def test_list_default_output(self, httpx_mock, resource: str, capsys) -> None:
        httpx_mock.add_response(json=_page([{"id": "x1", "name": f"test-{resource}"}]))
        rc = main([*_GLOBAL, resource, "list"])
        assert rc == 0
        captured = capsys.readouterr()
        assert "x1" in captured.out

    def test_list_json_output(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json=_page([{"id": "m1", "name": "fraud"}]))
        rc = main([*_GLOBAL, "--output", "json", "model", "list"])
        assert rc == 0
        output = capsys.readouterr().out
        data = json.loads(output)
        assert data["items"][0]["id"] == "m1"

    def test_list_yaml_output(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json=_page([{"id": "m1"}]))
        rc = main([*_GLOBAL, "--output", "yaml", "model", "list"])
        assert rc == 0
        captured = capsys.readouterr()
        assert "m1" in captured.out

    def test_list_with_filters(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json=_page([{"id": "m1", "name": "x", "owner": "alice"}]))
        rc = main([*_GLOBAL, "model", "list", "--owner", "alice", "--limit", "10"])
        assert rc == 0

    def test_list_empty_result(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json=_page([]))
        rc = main([*_GLOBAL, "model", "list"])
        assert rc == 0
        captured = capsys.readouterr()
        assert "no results" in captured.out.lower()


# ---------------------------------------------------------------------------
# Get commands
# ---------------------------------------------------------------------------

class TestGetCommands:
    def test_get_model(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "m1", "name": "fraud-detector", "owner": "alice"})
        rc = main([*_GLOBAL, "model", "get", "m1"])
        assert rc == 0
        assert "m1" in capsys.readouterr().out

    def test_get_returns_json(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "a1", "name": "art"})
        rc = main([*_GLOBAL, "--output", "json", "artifact", "get", "a1"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["id"] == "a1"


# ---------------------------------------------------------------------------
# Create commands
# ---------------------------------------------------------------------------

class TestCreateCommands:
    def test_create_model(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "mnew", "name": "my-model"})
        rc = main([*_GLOBAL, "--output", "json", "model", "create",
                   "--name", "my-model", "--description", "A test model", "--owner", "alice"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["id"] == "mnew"

    def test_create_with_tags(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "d2", "name": "ds"})
        rc = main([*_GLOBAL, "--output", "json", "dataset", "create",
                   "--name", "ds", "--tags", "ml,finance"])
        assert rc == 0

    def test_create_with_extra_fields(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "t1", "name": "tool"})
        rc = main([*_GLOBAL, "--output", "json", "tool", "create",
                   "--name", "tool", "--set", "type=api"])
        assert rc == 0


# ---------------------------------------------------------------------------
# Archive / restore / purge
# ---------------------------------------------------------------------------

class TestLifecycleCommands:
    def test_archive_model(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=204)
        rc = main([*_GLOBAL, "--output", "json", "model", "archive", "m1", "--reason", "obsolete"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["status"] == "archived"

    def test_restore_model(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "m1", "archived_at": None})
        rc = main([*_GLOBAL, "--output", "json", "model", "restore", "m1"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["archived_at"] is None

    def test_purge_model(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=204)
        rc = main([*_GLOBAL, "--output", "json", "model", "purge", "m1"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["status"] == "purged"


# ---------------------------------------------------------------------------
# Version commands
# ---------------------------------------------------------------------------

class TestVersionCommands:
    def test_versions_list(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json=_page([{"id": "v1", "version": "1.0"}]))
        rc = main([*_GLOBAL, "--output", "json", "model", "versions", "m1"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["items"][0]["version"] == "1.0"

    def test_version_get(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "v1", "version": "1.0", "lifecycle_status": "draft"})
        rc = main([*_GLOBAL, "--output", "json", "model", "version-get", "m1", "v1"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["lifecycle_status"] == "draft"

    def test_version_create(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=201, json={"id": "v2", "version": "2.0"})
        rc = main([*_GLOBAL, "--output", "json", "model", "version-create", "m1",
                   "--version", "2.0", "--framework", "pytorch"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["version"] == "2.0"

    def test_version_delete(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=204)
        rc = main([*_GLOBAL, "--output", "json", "model", "version-delete", "m1", "v1"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["status"] == "deleted"

    def test_version_lifecycle(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "v1", "lifecycle_status": "published"})
        rc = main([*_GLOBAL, "--output", "json", "model", "version-lifecycle", "m1", "v1",
                   "--status", "published"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["lifecycle_status"] == "published"

    def test_prompt_version_create_with_template(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(
            status_code=201,
            json={"id": "pv1", "version": "1.0", "template": "Hello {name}"},
        )
        rc = main([*_GLOBAL, "--output", "json", "prompt", "version-create", "p1",
                   "--version", "1.0", "--template", "Hello {name}"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["template"] == "Hello {name}"


# ---------------------------------------------------------------------------
# Content commands
# ---------------------------------------------------------------------------

class TestContentCommands:
    def test_content_upload(self, httpx_mock, tmp_path, capsys) -> None:
        fake_file = tmp_path / "model.pkl"
        fake_file.write_bytes(b"fake model bytes")
        httpx_mock.add_response(
            json={"id": "v1", "content_kind": "uploaded", "file_size": 16}
        )
        rc = main([*_GLOBAL, "--output", "json", "model", "content-upload",
                   "m1", "v1", "--file", str(fake_file)])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["content_kind"] == "uploaded"

    def test_content_verify(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"verified": True})
        rc = main([*_GLOBAL, "--output", "json", "model", "content-verify", "m1", "v1"])
        assert rc == 0


# ---------------------------------------------------------------------------
# Module workflow commands
# ---------------------------------------------------------------------------

class TestModuleWorkflow:
    def test_version_publish(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(
            status_code=201,
            json={"id": "mv1", "version": "1.0.0", "publish_status": "pending_approval"},
        )
        rc = main([*_GLOBAL, "--output", "json", "module", "version-publish",
                   "mod1", "--version", "1.0.0", "--changelog", "First release"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["publish_status"] == "pending_approval"

    def test_version_approve(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "mv1", "publish_status": "approved"})
        rc = main([*_GLOBAL, "--output", "json", "module", "version-approve", "mod1", "mv1"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["publish_status"] == "approved"

    def test_version_reject(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "mv1", "publish_status": "rejected"})
        rc = main([*_GLOBAL, "--output", "json", "module", "version-reject",
                   "mod1", "mv1", "--reason", "security review failed"])
        assert rc == 0


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

class TestSearchCommand:
    def test_search_basic(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(
            json=[{"id": "m1", "asset_type": "model", "name": "fraud"}]
        )
        rc = main([*_GLOBAL, "--output", "json", "search", "-q", "fraud", "--type", "model"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data[0]["id"] == "m1"

    def test_search_semantic(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json=[])
        rc = main([*_GLOBAL, "search", "--semantic", "-q", "risk"])
        assert rc == 0


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

class TestErrorHandling:
    def test_http_error_returns_exit_1(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(status_code=404, json={"detail": "not found"})
        rc = main([*_GLOBAL, "model", "get", "nonexistent"])
        assert rc == 1
        assert "Error" in capsys.readouterr().err

    def test_update_without_set_returns_exit_1(self, capsys) -> None:
        rc = main([*_GLOBAL, "model", "update", "m1"])
        assert rc == 1

    def test_content_upload_missing_file_returns_exit_1(self, capsys) -> None:
        rc = main([*_GLOBAL, "model", "content-upload", "m1", "v1",
                   "--file", "/nonexistent/model.pkl"])
        assert rc == 1


# ---------------------------------------------------------------------------
# Output formatting
# ---------------------------------------------------------------------------

class TestOutputFormatting:
    def test_table_output_has_headers(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json=_page([{"id": "m1", "name": "fraud"}]))
        main([*_GLOBAL, "--output", "table", "model", "list"])
        captured = capsys.readouterr()
        assert "ID" in captured.out or "id" in captured.out.lower()

    def test_yaml_output_format(self, httpx_mock, capsys) -> None:
        httpx_mock.add_response(json={"id": "m1", "name": "fraud"})
        main([*_GLOBAL, "--output", "yaml", "model", "get", "m1"])
        captured = capsys.readouterr()
        assert "id: m1" in captured.out or "id:" in captured.out
