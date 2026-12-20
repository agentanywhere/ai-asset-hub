"""SDK 0.6.0 content and version calls hit routes the API has.

0.5.0 sent POST content/presign-download and POST content/detach (no such
routes), dropped presign_model_upload's filename/replace, offered CLI lifecycle
choices the API refuses, and had no create_module_version for the CLI.
"""
from __future__ import annotations

import json

import pytest

from ai_asset_hub import Client
from ai_asset_hub.cli import main

BASE = "http://testserver"
KEY = "ahub_test"
_GLOBAL = ["--base-url", BASE, "--api-key", KEY]


@pytest.fixture()
def client() -> Client:
    return Client(base_url=BASE, api_key=KEY, max_retries=0)


@pytest.mark.parametrize("kind", ["model", "application", "tool", "artifact"])
def test_presign_download_uses_get_download_url(httpx_mock, client, kind) -> None:
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/api/v1/{kind}s/a1/versions/v1/content/download-url",
        json={"url": "http://testserver/blob"},
    )
    assert getattr(client, f"presign_{kind}_download")("a1", "v1") == {"url": "http://testserver/blob"}


@pytest.mark.parametrize("kind", ["model", "application", "tool", "artifact"])
def test_download_streams_through_the_api(httpx_mock, client, kind, tmp_path) -> None:
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/api/v1/{kind}s/a1/versions/v1/content/download",
        content=b"weights",
        match_headers={"X-API-Key": KEY},
    )
    out = getattr(client, f"download_{kind}_content")("a1", "v1", tmp_path / "w.bin")
    assert out.read_bytes() == b"weights"


def test_download_raises_on_404(httpx_mock, client, tmp_path) -> None:
    import httpx

    httpx_mock.add_response(status_code=404, json={"detail": "not uploaded"})
    with pytest.raises(httpx.HTTPStatusError):
        client.download_model_content("a1", "v1", tmp_path / "w.bin")


def test_detach_uses_delete_content(httpx_mock, client) -> None:
    httpx_mock.add_response(
        method="DELETE", url=f"{BASE}/api/v1/models/m1/versions/v1/content", status_code=204
    )
    assert client.detach_model_content("m1", "v1") is None


def test_presign_upload_passes_filename_and_replace(httpx_mock, client) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/api/v1/models/m1/versions/v1/content/presign-upload?filename=w.bin&replace=true",
        json={"upload_url": "u", "object_key": "k", "expires_seconds": 900},
    )
    assert client.presign_model_upload("m1", "v1", filename="w.bin", replace=True)["object_key"] == "k"


def test_commit_model_upload(httpx_mock, client) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/api/v1/models/m1/versions/v1/content/commit",
        match_json={"object_key": "k", "checksum_sha256": "ab"},
        json={"id": "v1"},
    )
    assert client.commit_model_upload("m1", "v1", "k", checksum_sha256="ab") == {"id": "v1"}


def test_cli_content_download(httpx_mock, capsys, tmp_path) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/api/v1/models/m1/versions/v1/content/download", content=b"abc"
    )
    dest = tmp_path / "m.bin"
    rc = main([*_GLOBAL, "--output", "json", "model", "content-download", "m1", "v1", "--dest", str(dest)])
    assert rc == 0
    assert dest.read_bytes() == b"abc"
    assert json.loads(capsys.readouterr().out)["downloaded_to"] == str(dest)


@pytest.mark.parametrize("status", ["published", "deprecated", "retired"])
def test_cli_lifecycle_accepts_api_states(httpx_mock, capsys, status) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/api/v1/models/m1/versions/v1/lifecycle",
        match_json={"status": status},
        json={"id": "v1", "lifecycle_status": status},
    )
    rc = main([*_GLOBAL, "--output", "json", "model", "version-lifecycle", "m1", "v1", "--status", status])
    assert rc == 0


@pytest.mark.parametrize("status", ["review", "approved", "archived"])
def test_cli_lifecycle_rejects_states_the_api_does_not_have(status) -> None:
    with pytest.raises(SystemExit):
        main([*_GLOBAL, "model", "version-lifecycle", "m1", "v1", "--status", status])


def test_cli_module_version_create(httpx_mock, capsys) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{BASE}/api/v1/modules/mod1/versions",
        match_json={"version": "1.0.0", "changelog": "first"},
        status_code=201,
        json={"id": "mv1", "version": "1.0.0"},
    )
    rc = main([*_GLOBAL, "--output", "json", "module", "version-create", "mod1",
               "--version", "1.0.0", "--changelog", "first"])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["id"] == "mv1"


def test_module_version_lifecycle_and_delete(httpx_mock, client) -> None:
    httpx_mock.add_response(
        method="POST", url=f"{BASE}/api/v1/modules/mod1/versions/v1/lifecycle", json={"id": "v1"}
    )
    httpx_mock.add_response(
        method="DELETE", url=f"{BASE}/api/v1/modules/mod1/versions/v1", status_code=204
    )
    assert client.set_module_version_lifecycle("mod1", "v1", "published") == {"id": "v1"}
    assert client.delete_module_version("mod1", "v1") is None
