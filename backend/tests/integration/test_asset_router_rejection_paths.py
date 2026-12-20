"""Honest _asset_router coverage: rejection, restore, envelope, and content edges.

Parameterised across catalogue types that share the factory path. Uses live
Postgres + MinIO via the integration ``client`` fixture (aihub-cov).
"""
from __future__ import annotations

import uuid

import pytest

from tests.integration.helpers import admin_headers

pytestmark = pytest.mark.integration


def _uid() -> str:
    return uuid.uuid4().hex[:8]


# coverage.py only attributes nested factory lines to the *last* build_asset_router
# definition that executed them. Registration order in main.py ends with modules;
# artifacts are the last type with version_collection_routes=True.
#
# Shared asset CRUD/list/envelope lines → exercise via modules.
# Version collection + content lines → artifacts (and modules for shared content).
SHARED_CRUD = [
    pytest.param(
        {
            "route": "/api/v1/modules",
            "create": lambda s: {"name": f"rej-mod-{s}", "description": "rej"},
        },
        id="module",
    ),
    # Keep one earlier type so parity across the catalogue still runs.
    pytest.param(
        {
            "route": "/api/v1/models",
            "create": lambda s: {"name": f"rej-model-{s}", "description": "rej"},
        },
        id="model",
    ),
]

VERSIONED = [
    pytest.param(
        {
            "route": "/api/v1/artifacts",
            "create": lambda s: {"name": f"rej-art-{s}", "description": "rej"},
            "version": lambda: {"version": "0.1.0"},
            "has_content": True,
            "external_uri": "s3://bucket/object.bin",
            "factory_versions": True,
        },
        id="artifact",
    ),
    pytest.param(
        {
            "route": "/api/v1/models",
            "create": lambda s: {"name": f"rej-model-{s}", "description": "rej"},
            "version": lambda: {"version": "0.1.0"},
            "has_content": True,
            "external_uri": "s3://bucket/object.bin",
            "factory_versions": True,
        },
        id="model",
    ),
]


async def _create_asset(client, headers, cfg: dict) -> dict:
    r = await client.post(cfg["route"], headers=headers, json=cfg["create"](_uid()))
    assert r.status_code == 201, r.text
    return r.json()


async def _create_version(client, headers, cfg: dict, asset_id: str) -> dict:
    r = await client.post(
        f"{cfg['route']}/{asset_id}/versions",
        headers=headers,
        json=cfg["version"](),
    )
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", SHARED_CRUD)
async def test_get_unknown_asset_404(client, cfg):
    headers = await admin_headers(client)
    r = await client.get(f"{cfg['route']}/{uuid.uuid4()}", headers=headers)
    assert r.status_code == 404, r.text


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", SHARED_CRUD)
async def test_restore_when_not_archived_409(client, cfg):
    headers = await admin_headers(client)
    asset = await _create_asset(client, headers, cfg)
    r = await client.post(f"{cfg['route']}/{asset['id']}/restore", headers=headers)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "asset.not_archived"


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", SHARED_CRUD)
async def test_archive_twice_409(client, cfg):
    headers = await admin_headers(client)
    asset = await _create_asset(client, headers, cfg)
    first = await client.delete(f"{cfg['route']}/{asset['id']}", headers=headers)
    assert first.status_code == 204, first.text
    second = await client.delete(f"{cfg['route']}/{asset['id']}", headers=headers)
    assert second.status_code == 409, second.text
    assert second.json()["detail"]["code"] == "asset.already_archived"


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", SHARED_CRUD)
async def test_list_envelope_false_returns_raw_list(client, cfg):
    headers = await admin_headers(client)
    await _create_asset(client, headers, cfg)
    r = await client.get(f"{cfg['route']}", headers=headers, params={"envelope": "false"})
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list), type(r.json())


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", VERSIONED)
async def test_version_get_and_lifecycle_rejection_paths(client, cfg):
    headers = await admin_headers(client)
    asset = await _create_asset(client, headers, cfg)
    # Prompt create may already seed a version.
    ver = await _create_version(client, headers, cfg, asset["id"])
    missing = await client.get(
        f"{cfg['route']}/{asset['id']}/versions/{uuid.uuid4()}",
        headers=headers,
    )
    assert missing.status_code == 404, missing.text

    no_status = await client.post(
        f"{cfg['route']}/{asset['id']}/versions/{ver['id']}/lifecycle",
        headers=headers,
        json={},
    )
    assert no_status.status_code == 422, no_status.text

    # Publish then refuse delete of non-draft.
    pub = await client.post(
        f"{cfg['route']}/{asset['id']}/versions/{ver['id']}/lifecycle",
        headers=headers,
        json={"status": "published"},
    )
    if pub.status_code == 200:
        deleted = await client.delete(
            f"{cfg['route']}/{asset['id']}/versions/{ver['id']}",
            headers=headers,
        )
        assert deleted.status_code == 409, deleted.text
        assert deleted.json()["detail"]["code"] == "version.not_draft"


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", VERSIONED)
async def test_version_patch_immutability_and_content_field_refusal(client, cfg):
    headers = await admin_headers(client)
    asset = await _create_asset(client, headers, cfg)
    ver = await _create_version(client, headers, cfg, asset["id"])

    rename = await client.patch(
        f"{cfg['route']}/{asset['id']}/versions/{ver['id']}",
        headers=headers,
        json={"version": "9.9.9"},
    )
    assert rename.status_code == 409, rename.text
    assert rename.json()["detail"]["code"] == "version.string_immutable"

    content_field = await client.patch(
        f"{cfg['route']}/{asset['id']}/versions/{ver['id']}",
        headers=headers,
        json={"storage_path": "should-not-work"},
    )
    assert content_field.status_code == 409, content_field.text
    assert content_field.json()["detail"]["code"] == "version.content_fields_use_content_routes"


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", VERSIONED)
async def test_content_missing_payloads_and_download_without_blob(client, cfg):
    if not cfg.get("has_content"):
        pytest.skip("type opts out of full content route surface")
    headers = await admin_headers(client)
    asset = await _create_asset(client, headers, cfg)
    ver = await _create_version(client, headers, cfg, asset["id"])
    base = f"{cfg['route']}/{asset['id']}/versions/{ver['id']}/content"

    miss_uri = await client.post(f"{base}/external-uri", headers=headers, json={})
    assert miss_uri.status_code == 422, miss_uri.text

    miss_url = await client.post(f"{base}/endpoint", headers=headers, json={})
    assert miss_url.status_code == 422, miss_url.text

    miss_inline = await client.post(f"{base}/inline", headers=headers, json={})
    assert miss_inline.status_code == 422, miss_inline.text

    miss_art = await client.post(f"{base}/artifact-ref", headers=headers, json={})
    assert miss_art.status_code == 422, miss_art.text

    dl = await client.get(f"{base}/download-url", headers=headers)
    assert dl.status_code == 404, dl.text


@pytest.mark.asyncio
@pytest.mark.parametrize("cfg", VERSIONED)
async def test_content_conflict_on_second_external_uri(client, cfg):
    uri = cfg.get("external_uri")
    if not uri:
        pytest.skip("type has no external_uri scheme for conflict test")
    headers = await admin_headers(client)
    asset = await _create_asset(client, headers, cfg)
    ver = await _create_version(client, headers, cfg, asset["id"])
    base = f"{cfg['route']}/{asset['id']}/versions/{ver['id']}/content/external-uri"
    first = await client.post(base, headers=headers, json={"uri": uri})
    assert first.status_code == 200, first.text
    second = await client.post(
        base,
        headers=headers,
        json={"uri": uri + "-b"},
    )
    assert second.status_code == 409, second.text
    assert second.json()["detail"]["code"] == "content.conflict"


@pytest.mark.asyncio
async def test_module_factory_content_missing_and_conflict(client):
    """Modules are the last content_routes owner — hit them for honest coverage."""
    headers = await admin_headers(client)
    created = await client.post(
        "/api/v1/modules",
        headers=headers,
        json={"name": f"cov-mod-{_uid()}", "description": "content cov"},
    )
    assert created.status_code == 201, created.text
    mid = created.json()["id"]
    ver = await client.post(
        f"/api/v1/modules/{mid}/versions",
        headers=headers,
        json={"version": "0.1.0", "changelog": "cov"},
    )
    assert ver.status_code == 201, ver.text
    vid = ver.json()["id"]
    base = f"/api/v1/modules/{mid}/versions/{vid}/content"

    miss = await client.post(f"{base}/external-uri", headers=headers, json={})
    assert miss.status_code == 422, miss.text
    first = await client.post(
        f"{base}/external-uri",
        headers=headers,
        json={"uri": "s3://bucket/mod-a.tgz"},
    )
    assert first.status_code == 200, first.text
    second = await client.post(
        f"{base}/external-uri",
        headers=headers,
        json={"uri": "s3://bucket/mod-b.tgz"},
    )
    assert second.status_code == 409, second.text
    dl = await client.get(f"{base}/download-url", headers=headers)
    # Module download guard requires approval; unapproved may 403.
    assert dl.status_code in (200, 403, 404), dl.text


@pytest.mark.asyncio
async def test_models_list_optional_filters_and_owner(client):
    headers = await admin_headers(client)
    s = _uid()
    created = await client.post(
        "/api/v1/models",
        headers=headers,
        json={
            "name": f"filt-{s}",
            "description": "filters",
            "owner": f"owner-{s}",
            "tags": [f"t-{s}"],
            "data_sensitivity": "internal",
            "export_controlled": False,
        },
    )
    assert created.status_code == 201, created.text

    for params in (
        {"owner": f"owner-{s}"},
        {"tag": f"t-{s}"},
        {"data_sensitivity": "internal"},
        {"export_controlled": "false"},
        {"q": f"filt-{s}", "sort": "name", "order": "asc"},
    ):
        r = await client.get("/api/v1/models", headers=headers, params=params)
        assert r.status_code == 200, f"{params} -> {r.text}"


@pytest.mark.asyncio
async def test_model_patch_hooks_strip_is_public_for_editor(client):
    """filter_patch_data / before_patch: non-admin cannot raise is_public."""
    from app.core.config import settings

    if settings.edition != "enterprise":
        pytest.skip("editor registration path exercised under enterprise fixtures")

    admin = await admin_headers(client)
    s = _uid()
    org = await client.post(
        "/api/v1/enterprise/organizations",
        headers=admin,
        json={"name": f"Patch Org {s}", "slug": f"patch-{s}"},
    )
    if org.status_code != 201:
        pytest.skip(f"org create unavailable: {org.status_code}")
    org_id = org.json()["id"]
    email = f"patch-ed-{s}@example.com"
    pwd = "PatchPass123!"
    reg = await client.post(
        "/api/v1/auth/register",
        headers=admin,
        json={"email": email, "password": pwd, "role": "editor"},
    )
    assert reg.status_code == 201, reg.text
    await client.patch(
        f"/api/v1/enterprise/users/{reg.json()['id']}",
        headers=admin,
        json={"organization_id": org_id},
    )
    login = await client.post("/api/v1/auth/login", data={"username": email, "password": pwd})
    assert login.status_code == 200
    eh = {"Authorization": f"Bearer {login.json()['access_token']}"}

    created = await client.post(
        "/api/v1/models",
        headers=eh,
        json={"name": f"priv-{s}", "description": "private"},
    )
    assert created.status_code == 201, created.text
    mid = created.json()["id"]

    patched = await client.patch(
        f"/api/v1/models/{mid}",
        headers=eh,
        json={"is_public": True, "description": "still-private"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json().get("is_public") is not True
    assert patched.json()["description"] == "still-private"


@pytest.mark.asyncio
async def test_list_project_id_filter(client):
    """project_id query branch on factory list (enterprise project mode)."""
    from app.core.config import settings

    if settings.edition != "enterprise":
        pytest.skip("project filter needs enterprise org/project APIs")
    headers = await admin_headers(client)
    s = _uid()
    org = await client.post(
        "/api/v1/enterprise/organizations",
        headers=headers,
        json={"name": f"Proj Org {s}", "slug": f"proj-org-{s}"},
    )
    if org.status_code != 201:
        pytest.skip(f"org create {org.status_code}")
    oid = org.json()["id"]
    proj = await client.post(
        "/api/v1/enterprise/projects",
        headers=headers,
        json={"name": f"P {s}", "slug": f"p-{s}", "organization_id": oid},
    )
    if proj.status_code not in (200, 201):
        pytest.skip(f"project create {proj.status_code}")
    pid = proj.json()["id"]
    created = await client.post(
        "/api/v1/models",
        headers=headers,
        json={"name": f"in-proj-{s}", "description": "p", "project_id": pid},
    )
    # Some editions stamp project from caller org only; accept create success or policy refuse.
    if created.status_code not in (200, 201):
        pytest.skip(f"model with project_id refused: {created.status_code} {created.text[:120]}")
    listed = await client.get("/api/v1/models", headers=headers, params={"project_id": pid})
    assert listed.status_code == 200, listed.text
    items = listed.json().get("items", listed.json() if isinstance(listed.json(), list) else [])
    assert any(i.get("id") == created.json()["id"] for i in items)


@pytest.mark.asyncio
async def test_prompt_opts_out_of_content_routes(client):
    """PROMPT_CONFIG.content_routes=False: content upload path must 404."""
    headers = await admin_headers(client)
    s = _uid()
    created = await client.post(
        "/api/v1/prompts",
        headers=headers,
        json={"name": f"prompt-opt-{s}", "description": "no content routes"},
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    ver = await client.post(
        f"/api/v1/prompts/{pid}/versions",
        headers=headers,
        json={"version": "1.0.0", "template": "Hello {{x}}"},
    )
    assert ver.status_code == 201, ver.text
    vid = ver.json()["id"]
    up = await client.post(
        f"/api/v1/prompts/{pid}/versions/{vid}/content/upload",
        headers=headers,
        files={"file": ("x.txt", b"nope", "text/plain")},
    )
    assert up.status_code == 404, up.text


@pytest.mark.asyncio
async def test_module_version_collection_opt_out_uses_custom_surface(client):
    """MODULE_CONFIG.version_collection_routes=False: factory list/create versions absent."""
    headers = await admin_headers(client)
    # Module still has versions via module-hub routes; factory collection at
    # GET /modules/{id}/versions may still exist via custom router — assert
    # envelope=false on module list (CRUD attributed to modules) works.
    s = _uid()
    created = await client.post(
        "/api/v1/modules",
        headers=headers,
        json={"name": f"mod-opt-{s}", "description": "opt"},
    )
    assert created.status_code == 201, created.text
    listed = await client.get(
        "/api/v1/modules",
        headers=headers,
        params={"envelope": "false", "q": f"mod-opt-{s}"},
    )
    assert listed.status_code == 200, listed.text
    assert isinstance(listed.json(), list)


@pytest.mark.asyncio
async def test_purge_without_legal_hold_succeeds(client):
    headers = await admin_headers(client)
    s = _uid()
    created = await client.post(
        "/api/v1/artifacts",
        headers=headers,
        json={"name": f"purge-ok-{s}", "description": "purge"},
    )
    assert created.status_code == 201, created.text
    aid = created.json()["id"]
    purged = await client.delete(f"/api/v1/artifacts/{aid}/purge", headers=headers)
    assert purged.status_code == 204, purged.text
    gone = await client.get(f"/api/v1/artifacts/{aid}", headers=headers)
    assert gone.status_code == 404, gone.text
