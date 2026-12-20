"""Audit coverage gate: every mutating OpenAPI route must declare an audit action.

Replaces the vacuous `_asset_router.py` keyword grep. The gate:

1. Enumerates POST/PUT/PATCH/DELETE paths from the live OpenAPI schema.
2. Resolves each route through ``expected_audit_action`` (single source — unknown
   paths raise, so a new mutating endpoint cannot silently skip the matrix).
3. Asserts the expected action is among the actions registered via
   ``record_audit_event`` / ``_audit_unified`` in ``app/`` source (AST scan).
4. Allows explicit gaps only via ``scripts/audit_route_exemptions.txt``
   (``KEY | reason``; empty reason / duplicate / malformed line fatal; stale
   exemptions fail when the route later gains a registered audit action).

Anti-vacuous: fails if the enumeration is empty or drops known landmarks.

Live checks retained: model create / archive must write ``audit_events`` rows.
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import re
import uuid
from pathlib import Path

import httpx
import pytest
from fastapi.routing import APIRoute

from app.core.config import settings
from app.core.commercial_routes import COMMERCIAL_ROUTE_MANIFEST

pytestmark = pytest.mark.integration

BACKEND_ROOT = Path(__file__).resolve().parents[2]
APP_ROOT = BACKEND_ROOT / "app"
COMMERCIAL_ROOT = BACKEND_ROOT / "aihub_commercial"
EXEMPTIONS_PATH = BACKEND_ROOT.parent / "scripts" / "audit_route_exemptions.txt"

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
MIN_MUTATING_ROUTES = 150
MIN_COMMUNITY_MUTATING_ROUTES = 140
LANDMARK_ROUTES = (
    "POST /api/v1/models",
    "DELETE /api/v1/models/{asset_id}/purge",
    "POST /api/v1/scim/v2/Users",
    "POST /api/v1/governance/cross-tenant-grants",
    "POST /api/v1/auth/login",
)
COMMUNITY_LANDMARK_ROUTES = (
    "POST /api/v1/models",
    "DELETE /api/v1/models/{asset_id}/purge",
    "POST /api/v1/auth/login",
)

_CATALOGUE_TYPE_TO_SINGULAR = {
    "models": "model",
    "datasets": "dataset",
    "prompts": "prompt",
    "applications": "application",
    "tools": "tool",
    "artifacts": "artifact",
    "modules": "module",
}

_EXEMPT_RE = re.compile(r"^(.+?)\s*\|\s*(.+)$")

# Explicit non-factory expectations. ``None`` means "no audit claimed" and the
# route must appear in scripts/audit_route_exemptions.txt.
_EXPLICIT_AUDIT_EXPECTATIONS: dict[str, str | None] = {
    "POST /api/v1/auth/login": "login",
    "PUT /api/v1/storage/filesystem/object": None,
    "POST /api/v1/auth/logout": None,
    "POST /api/v1/auth/forgot-password": None,
    "POST /api/v1/auth/reset-password": "password_reset_complete",
    "POST /api/v1/auth/change-password": "password_change",
    "POST /api/v1/auth/register": "user_register",
    "POST /api/v1/auth/api-keys": "api_key_create",
    "DELETE /api/v1/auth/api-keys/{key_id}": "api_key_revoke",
    "POST /api/v1/auth/saml/acs": None,
    "POST /api/v1/governance/cross-tenant-grants": "cross_tenant_grant_create",
    "DELETE /api/v1/governance/cross-tenant-grants/{grant_id}": "cross_tenant_grant_revoke",
    "POST /api/v1/governance/legal-holds": "legal_hold_create",
    "POST /api/v1/governance/legal-holds/{hold_id}/release": "legal_hold_release",
    "PUT /api/v1/governance/organizations/{organization_id}/retention-policies/{resource_type}": None,
    "POST /api/v1/governance/catalog-retention/apply": "catalog_retention_apply",
    "POST /api/v1/governance/module-package-retention/apply": "module_package_retention_apply",
    "PATCH /api/v1/governance/catalog-assets/{resource_type}/{asset_id}/approval": "catalog_approval_update",
    "POST /api/v1/scim/v2/Groups": "scim.group.create",
    "PUT /api/v1/scim/v2/Groups/{group_id}": "scim.group.replace",
    "PATCH /api/v1/scim/v2/Groups/{group_id}": "scim.group.patch",
    "DELETE /api/v1/scim/v2/Groups/{group_id}": "scim.group.delete",
    "POST /api/v1/scim/v2/Users": "scim.user.create",
    "PUT /api/v1/scim/v2/Users/{user_id}": "scim.user.replace",
    "PATCH /api/v1/scim/v2/Users/{user_id}": "scim.user.patch",
    "DELETE /api/v1/scim/v2/Users/{user_id}": "scim.user.deactivate",
    "POST /api/v1/saved-searches": None,
    "DELETE /api/v1/saved-searches/{search_id}": None,
    "POST /api/v1/embed/backfill": None,
    "POST /api/v1/audit/prune": None,
    "POST /api/v1/discovery/featured": None,
    "DELETE /api/v1/discovery/featured/{pin_id}": None,
    "POST /api/v1/discovery/assist": None,
    "POST /api/v1/lineage/edges": None,
    "DELETE /api/v1/lineage/edges/{edge_id}": None,
    "POST /api/v1/experiments/runs": None,
    "PATCH /api/v1/experiments/runs/{run_id}": None,
    "POST /api/v1/evaluations/benchmark-presets": None,
    "POST /api/v1/evaluations/runs": None,
    "PATCH /api/v1/evaluations/runs/{run_id}": None,
    "POST /api/v1/observability/notifications/test": None,
    "POST /api/v1/demo/seed": None,
}


def _uid() -> str:
    return uuid.uuid4().hex[:8]


async def _login(client) -> dict[str, str]:
    from app.core.config import settings

    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _audit_rows(action: str, resource_id: str | None = None):
    from sqlalchemy import select

    from app.core.database import get_db
    from app.models.audit_unified import AuditEvent

    sessions = get_db()
    db = await sessions.__anext__()
    try:
        stmt = select(AuditEvent).where(AuditEvent.action == action)
        if resource_id is not None:
            stmt = stmt.where(AuditEvent.resource_id == resource_id)
        return list((await db.execute(stmt)).scalars().all())
    finally:
        await sessions.aclose()


def route_key(method: str, path: str) -> str:
    return f"{method.upper()} {path}"


def load_exemptions(path: Path = EXEMPTIONS_PATH) -> dict[str, str]:
    """Parse ``KEY | reason`` exemptions; empty reason / duplicate / bad line fatal."""
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _EXEMPT_RE.match(line)
        if not m:
            raise RuntimeError(f"bad exemption line in {path}: {raw!r}")
        key, reason = m.group(1).strip(), m.group(2).strip()
        if not reason:
            raise RuntimeError(f"exemption {key} has empty reason in {path}")
        if key in out:
            raise RuntimeError(f"duplicate exemption {key} in {path}")
        out[key] = reason
    return out


def expected_audit_action(method: str, path: str) -> str | None:
    """Single source of audit expectations for every mutating OpenAPI route.

    Returns the action string that must appear in a ``record_audit_event`` /
    ``_audit_unified`` call site, or ``None`` when the route is allowed to lack
    audit only via the exemptions file. Raises ``KeyError`` for unknown routes
    so a newly shipped mutating endpoint cannot omit a matrix row.
    """
    method = method.upper()
    key = route_key(method, path)

    if path.startswith("/api/v1/enterprise/"):
        return None

    if key in _EXPLICIT_AUDIT_EXPECTATIONS:
        return _EXPLICIT_AUDIT_EXPECTATIONS[key]

    parts = path.strip("/").split("/")
    if len(parts) < 3 or parts[0] != "api" or parts[1] != "v1":
        raise KeyError(key)
    typ = parts[2]
    if typ not in _CATALOGUE_TYPE_TO_SINGULAR:
        raise KeyError(key)

    singular = _CATALOGUE_TYPE_TO_SINGULAR[typ]
    rest = parts[3:]

    if method == "POST" and not rest:
        return f"{singular}.create"
    if method == "PATCH" and len(rest) == 1:
        return f"{singular}.update"
    if method == "DELETE" and len(rest) == 1:
        return f"{singular}.archive"
    if method == "POST" and len(rest) == 2 and rest[1] == "restore":
        return f"{singular}.restore"
    if method == "DELETE" and len(rest) == 2 and rest[1] == "purge":
        return f"{singular}.purge"

    if typ == "prompts" and rest == ["{prompt_id}", "preview"]:
        return None
    if typ == "artifacts" and rest == ["{artifact_id}", "upload"]:
        return None
    if typ == "modules":
        if rest == ["{module_id}", "versions", "{version_id}", "upload"]:
            return "upload_module_package"
        if rest == ["{module_id}", "versions", "{version_id}", "approve"]:
            return "approve_module_version"
        if rest == ["{module_id}", "versions", "{version_id}", "reject"]:
            return "reject_module_version"
        if rest == ["{module_id}", "versions", "{version_id}", "verify-signature"]:
            return None
        if method == "PATCH" and rest == [
            "{module_id}",
            "versions",
            "{version_id}",
            "supply-chain",
        ]:
            return None

    if "versions" in rest:
        after = rest[rest.index("versions") + 1 :]
        if method == "POST" and after == []:
            return f"{singular}.version.create"
        if method == "PATCH" and len(after) == 1:
            return f"{singular}.version.update"
        if method == "DELETE" and len(after) == 1:
            return f"{singular}.version.delete"
        if after[-1:] == ["lifecycle"]:
            return f"{singular}.version.lifecycle"
        if "content" in after:
            kind = after[-1]
            content_map = {
                "external-uri": f"{singular}.content.external_uri",
                "endpoint": f"{singular}.content.endpoint",
                "artifact-ref": f"{singular}.content.artifact_ref",
                "inline": f"{singular}.content.inline",
                "upload": f"{singular}.content.upload",
                "verify": "content.verify",
                "presign-upload": None,
                "commit": None,
            }
            if kind == "content" and method == "DELETE":
                return f"{singular}.content.detach"
            if kind in content_map:
                return content_map[kind]

    raise KeyError(key)


def collect_registered_audit_actions(
    source_roots: tuple[Path, ...] = (APP_ROOT, COMMERCIAL_ROOT),
) -> set[str]:
    """Scan core and installed plugin sources for registered audit actions."""
    actions: set[str] = set()
    suffixes: set[str] = set()

    class Visitor(ast.NodeVisitor):
        def visit_Call(self, node: ast.Call) -> None:
            name: str | None = None
            if isinstance(node.func, ast.Name):
                name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
            if name in {"record_audit_event", "_audit_unified"}:
                for kw in node.keywords:
                    if kw.arg != "action":
                        continue
                    value = kw.value
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        actions.add(value.value)
                    elif isinstance(value, ast.JoinedStr):
                        parts: list[tuple[str, str | None]] = []
                        for val in value.values:
                            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                                parts.append(("lit", val.value))
                            else:
                                parts.append(("dyn", None))
                        if (
                            len(parts) >= 2
                            and parts[0][0] == "dyn"
                            and parts[1][0] == "lit"
                            and parts[1][1]
                        ):
                            suffixes.add(parts[1][1])
            self.generic_visit(node)

    for source_root in source_roots:
        for path in source_root.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except SyntaxError:
                continue
            Visitor().visit(tree)

    from app.api.asset_configs import (
        APPLICATION_CONFIG,
        ARTIFACT_CONFIG,
        DATASET_CONFIG,
        MODEL_CONFIG,
        MODULE_CONFIG,
        PROMPT_CONFIG,
        TOOL_CONFIG,
    )

    for cfg in (
        MODEL_CONFIG,
        DATASET_CONFIG,
        PROMPT_CONFIG,
        APPLICATION_CONFIG,
        TOOL_CONFIG,
        ARTIFACT_CONFIG,
        MODULE_CONFIG,
    ):
        for suffix in suffixes:
            actions.add(f"{cfg.name}{suffix}")
    return actions


def enumerate_mutating_openapi_routes(openapi_schema: dict) -> list[str]:
    paths = openapi_schema.get("paths") or {}
    keys: list[str] = []
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method in MUTATING_METHODS:
            if method.lower() in path_item:
                keys.append(route_key(method, path))
    return sorted(keys)


def _endpoint_source_has_record_audit(app, method: str, path: str) -> bool:
    """True when the FastAPI endpoint (or its immediate wrapper) mentions record_audit_event."""
    method = method.upper()

    def visit(routes, prefix: str = ""):
        for route in routes:
            if isinstance(route, APIRoute):
                yield prefix + route.path, route
                continue
            # FastAPI 0.140 keeps included routers lazy rather than flattening
            # their APIRoutes into app.routes. Traverse that public object graph
            # so the staleness check still inspects the actual handler source.
            original_router = getattr(route, "original_router", None)
            include_context = getattr(route, "include_context", None)
            if original_router is not None and include_context is not None:
                yield from visit(
                    original_router.routes,
                    prefix + include_context.prefix,
                )

    for effective_path, route in visit(app.routes):
        if effective_path == path and method in (route.methods or set()):
            try:
                src = inspect.getsource(route.endpoint)
            except (OSError, TypeError):
                continue
            if "record_audit_event" in src or "_audit_unified" in src:
                return True
    return False


def test_openapi_mutating_routes_have_registered_audit_actions():
    """Every mutating OpenAPI route maps to a registered audit action (or exemption)."""
    from app.main import app

    openapi_schema = app.openapi()
    keys = enumerate_mutating_openapi_routes(openapi_schema)
    if settings.edition != "enterprise":
        refusal_stub_keys = {
            route_key(method, path)
            for method, path in COMMERCIAL_ROUTE_MANIFEST
            if method in MUTATING_METHODS
        }
        missing_stubs = refusal_stub_keys.difference(keys)
        assert not missing_stubs, (
            "Community Commercial refusal stubs missing from OpenAPI:\n"
            + "\n".join(f"  · {key}" for key in sorted(missing_stubs))
        )
        # These schema-visible routes are executable public contracts, but their
        # only Community behaviour is a 403 refusal. They cannot mutate durable
        # state, so the audit-action gate continues to cover the core mutating
        # surface while the stub-manifest tests cover every refusal separately.
        keys = [key for key in keys if key not in refusal_stub_keys]
    minimum = (
        MIN_MUTATING_ROUTES
        if settings.edition == "enterprise"
        else MIN_COMMUNITY_MUTATING_ROUTES
    )
    landmarks = (
        LANDMARK_ROUTES
        if settings.edition == "enterprise"
        else COMMUNITY_LANDMARK_ROUTES
    )

    assert len(keys) >= minimum, (
        f"Anti-vacuous guard: expected >= {minimum} mutating OpenAPI "
        f"routes, found {len(keys)}. Enumeration likely broke."
    )
    for landmark in landmarks:
        assert landmark in keys, (
            f"Anti-vacuous guard: landmark route missing from OpenAPI enumeration: "
            f"{landmark}"
        )

    registered = collect_registered_audit_actions()
    assert registered, "Anti-vacuous guard: no record_audit_event actions found in app/"

    exemptions = load_exemptions()
    for key in exemptions:
        if key not in keys and settings.edition == "enterprise":
            raise AssertionError(
                f"exemption {key} does not match any mutating OpenAPI route"
            )

    gaps: list[str] = []
    stale: list[str] = []
    unknown: list[str] = []

    for key in keys:
        method, _, path = key.partition(" ")
        try:
            expected = expected_audit_action(method, path)
        except KeyError:
            unknown.append(key)
            continue

        has_action = bool(expected) and expected in registered
        if expected is None:
            has_action = _endpoint_source_has_record_audit(app, method, path)

        if key in exemptions:
            if has_action:
                stale.append(key)
            continue

        if not has_action:
            detail = (
                "no audit expectation (must exempt or assign an action)"
                if expected is None
                else f"expected action {expected!r} is not registered via record_audit_event"
            )
            gaps.append(f"{key}: {detail}")

    assert not unknown, (
        "Mutating OpenAPI routes missing from expected_audit_action (matrix omit):\n"
        + "\n".join(f"  · {k}" for k in unknown)
    )
    assert not stale, (
        "Stale exemptions — route now has a registered audit action; "
        "delete from scripts/audit_route_exemptions.txt:\n"
        + "\n".join(f"  · {k}" for k in stale)
    )
    assert not gaps, (
        f"Audit coverage gaps ({len(gaps)}):\n"
        + "\n".join(f"  · {g}" for g in gaps)
        + "\nAdd a temporary exemption only with a stated reason, or wire record_audit_event."
    )


@pytest.mark.asyncio
async def test_openapi_http_enumeration_matches_app_schema(client):
    """HTTP ``/openapi.json`` agrees with ``app.openapi()`` on mutating route count."""
    from app.main import app

    r = await client.get("/openapi.json")
    assert r.status_code == 200, r.text
    http_keys = set(enumerate_mutating_openapi_routes(r.json()))
    app_keys = set(enumerate_mutating_openapi_routes(app.openapi()))
    assert http_keys == app_keys
    minimum = (
        MIN_MUTATING_ROUTES
        if settings.edition == "enterprise"
        else MIN_COMMUNITY_MUTATING_ROUTES
    )
    assert len(http_keys) >= minimum


@pytest.mark.asyncio
async def test_model_create_writes_audit_event(client):
    """POST /models → 201 must produce an audit_events row with action=model.create."""
    headers = await _login(client)
    name = f"model-audit-{_uid()}"
    r = await client.post(
        "/api/v1/models",
        json={"name": name, "description": "audit coverage"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    asset_id = r.json()["id"]

    from sqlalchemy import select

    from app.core.database import get_db
    from app.models.audit_unified import AuditEvent

    async for db in get_db():
        rows = (
            (
                await db.execute(
                    select(AuditEvent).where(
                        AuditEvent.action == "model.create",
                        AuditEvent.resource_id == asset_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert rows, (
            f"No model.create audit event found for asset {asset_id}. "
            "Check record_audit_event in the create_asset handler."
        )
        break


@pytest.mark.asyncio
async def test_model_archive_writes_audit_event(client):
    """DELETE /models/{id} → 204 must produce an audit_events row with action=model.archive."""
    headers = await _login(client)
    r = await client.post(
        "/api/v1/models",
        json={"name": f"model-arch-{_uid()}", "description": "audit coverage"},
        headers=headers,
    )
    assert r.status_code == 201
    asset_id = r.json()["id"]

    r_del = await client.delete(f"/api/v1/models/{asset_id}", headers=headers)
    assert r_del.status_code == 204

    from sqlalchemy import select

    from app.core.database import get_db
    from app.models.audit_unified import AuditEvent

    async for db in get_db():
        rows = (
            (
                await db.execute(
                    select(AuditEvent).where(
                        AuditEvent.action == "model.archive",
                        AuditEvent.resource_id == asset_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert rows, f"No model.archive audit event found for asset {asset_id}."
        break


@pytest.mark.asyncio
async def test_logout_writes_user_audit_event(client):
    headers = await _login(client)
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    user_id = me.json()["id"]

    response = await client.post("/api/v1/auth/logout", headers=headers)
    assert response.status_code == 200, response.text
    rejected = await client.get("/api/v1/auth/me", headers=headers)
    assert rejected.status_code == 401, rejected.text

    rows = await _audit_rows("logout", user_id)
    assert rows
    assert rows[-1].resource_type == "user"
    assert str(rows[-1].actor_user_id) == user_id
    assert rows[-1].details["token_revoked"] is True
    assert rows[-1].details["jti"]


@pytest.mark.asyncio
async def test_forgot_password_writes_privacy_safe_user_audit_event(client):
    headers = await _login(client)
    email = f"audit-reset-{_uid()}@example.com"
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "audit-test-password-123",
            "role": "viewer",
        },
        headers=headers,
    )
    assert registered.status_code == 201, registered.text

    response = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": email},
    )
    assert response.status_code == 200, response.text

    rows = await _audit_rows("password_reset_request")
    assert rows
    event = rows[-1]
    assert event.resource_type == "user"
    assert event.resource_id == registered.json()["id"]
    assert event.details
    assert "email" not in event.details


@pytest.mark.asyncio
async def test_model_presign_and_commit_write_content_audit_events(client):
    headers = await _login(client)
    create = await client.post(
        "/api/v1/models",
        json={"name": f"model-content-audit-{_uid()}"},
        headers=headers,
    )
    assert create.status_code == 201, create.text
    model_id = create.json()["id"]
    version = await client.post(
        f"/api/v1/models/{model_id}/versions",
        json={"version": f"1.0.{int(_uid(), 16)}"},
        headers=headers,
    )
    assert version.status_code == 201, version.text
    version_id = version.json()["id"]

    presign = await client.post(
        f"/api/v1/models/{model_id}/versions/{version_id}/content/presign-upload",
        params={"filename": "audit.bin"},
        headers=headers,
    )
    assert presign.status_code == 200, presign.text
    payload = b"audit-content"
    upload_url = presign.json()["upload_url"]
    async with httpx.AsyncClient(timeout=30.0) as external:
        upload = await external.put(
            upload_url,
            content=payload,
            headers={"Content-Type": "application/octet-stream"},
        )
    assert upload.status_code in {200, 201}, upload.text

    committed = await client.post(
        f"/api/v1/models/{model_id}/versions/{version_id}/content/commit",
        json={
            "object_key": presign.json()["object_key"],
            "checksum_sha256": hashlib.sha256(payload).hexdigest(),
            "content_type": "application/octet-stream",
            "expected_size": len(payload),
        },
        headers=headers,
    )
    assert committed.status_code == 200, committed.text

    presign_rows = await _audit_rows("model.content.presign_upload", model_id)
    commit_rows = await _audit_rows("model.content.commit", model_id)
    assert presign_rows and commit_rows
    assert presign_rows[-1].resource_type == "model"
    assert presign_rows[-1].details["version_id"] == version_id
    assert commit_rows[-1].resource_type == "model"
    assert commit_rows[-1].details["version_id"] == version_id


@pytest.mark.asyncio
async def test_saved_search_create_and_delete_write_audit_events(client):
    headers = await _login(client)
    created = await client.post(
        "/api/v1/saved-searches",
        json={"name": f"audit-search-{_uid()}", "params": {"q": "audit"}},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    search_id = created.json()["id"]
    deleted = await client.delete(
        f"/api/v1/saved-searches/{search_id}",
        headers=headers,
    )
    assert deleted.status_code == 204, deleted.text

    create_rows = await _audit_rows("saved_search.create", search_id)
    delete_rows = await _audit_rows("saved_search.delete", search_id)
    assert create_rows and delete_rows
    assert create_rows[-1].resource_type == "saved_search"
    assert delete_rows[-1].resource_type == "saved_search"


@pytest.mark.asyncio
async def test_lineage_create_and_delete_write_audit_events(client):
    headers = await _login(client)
    created = await client.post(
        "/api/v1/lineage/edges",
        json={
            "from_asset_type": "model",
            "from_asset_id": str(uuid.uuid4()),
            "to_asset_type": "dataset",
            "to_asset_id": str(uuid.uuid4()),
            "relation": "derived_from",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    edge_id = created.json()["id"]
    deleted = await client.delete(
        f"/api/v1/lineage/edges/{edge_id}",
        headers=headers,
    )
    assert deleted.status_code == 204, deleted.text

    create_rows = await _audit_rows("lineage.edge.create", edge_id)
    delete_rows = await _audit_rows("lineage.edge.delete", edge_id)
    assert create_rows and delete_rows
    assert create_rows[-1].resource_type == "lineage_edge"
    assert delete_rows[-1].resource_type == "lineage_edge"


@pytest.mark.asyncio
@pytest.mark.skipif(
    settings.edition != "enterprise",
    reason="Commercial plugin route is absent in Community",
)
async def test_enterprise_organization_create_writes_audit_event(client, monkeypatch):
    from aihub_commercial.api import enterprise_api

    monkeypatch.setattr(enterprise_api, "require_enterprise", lambda: None)
    headers = await _login(client)
    created = await client.post(
        "/api/v1/enterprise/organizations",
        json={
            "name": "Audit Test Organisation",
            "slug": f"audit-org-{_uid()}",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    organization_id = created.json()["id"]

    rows = await _audit_rows("enterprise.organization.create", organization_id)
    assert rows
    assert rows[-1].resource_type == "organization"
    assert rows[-1].details["slug"] == created.json()["slug"]
