#!/usr/bin/env python3
"""Execute AI Asset Hub functional test cases against a live stack.

Usage (stack must be up):
  python3 scripts/run_functional_test_cases.py [options]

Options:
  --phase N                Run only cases belonging to phase N.
  --edition community      Execute the Community catalogue.
  --junit-xml PATH         Write a JUnit XML report.
  --write-results-json PATH
                           Persist raw results for release assertion.
  --pass-label NAME        Label recorded in Actual Result.
  --help, -h               Show this message and exit.

Environment variables (all optional — fall back to sensible defaults for local dev):
  AHUB_BASE_URL      API base URL        (default: http://localhost:9001)
  AHUB_UI_URL        Frontend URL        (default: http://localhost:9000)
  AHUB_ADMIN_EMAIL   Bootstrap admin e-mail   (default: admin@localhost)
  AHUB_ADMIN_PASSWORD  Bootstrap admin password (default: admin-change-me)
  AHUB_DOCKER_PROJECT  Compose project whose Redis rate-limit keys may be reset
  AHUB_MAILHOG_URL   MailHog HTTP API (password-reset assertions)
  AHUB_MLFLOW_URL    MLflow health URL (ENT-006)
  AHUB_METRICS_TOKEN Bearer token for GET /metrics

Reads:  docs/qa/AI_Asset_Hub_Functional_Test_Cases.xlsx
Writes: docs/qa/AI_Asset_Hub_Functional_Test_Cases_YYYY-MM-DD.xlsx

Stack control: ./scripts/test_stack.sh (see docs/DOCKER.md and CONTRIBUTING.md)
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import sys
import tarfile
import traceback
import uuid
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx
from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "qa" / "AI_Asset_Hub_Functional_Test_Cases.xlsx"
BASE = os.environ.get("AHUB_BASE_URL", "http://localhost:9001")
UI = os.environ.get("AHUB_UI_URL", "http://localhost:9000")
ADMIN_EMAIL = os.environ.get("AHUB_ADMIN_EMAIL", "admin@localhost")
ADMIN_PASSWORD = os.environ.get("AHUB_ADMIN_PASSWORD", "admin-change-me")

Result = tuple[str, str]  # status, actual/notes


class Ctx:
    def __init__(self) -> None:
        self.client = httpx.Client(base_url=BASE, timeout=30.0, follow_redirects=True)
        self.admin_token: str | None = None
        self.admin_headers: dict[str, str] = {}
        self.viewer_token: str | None = None
        self.viewer_headers: dict[str, str] = {}
        self.editor_token: str | None = None
        self.editor_headers: dict[str, str] = {}
        self.edition = "unknown"
        self.api_key: str | None = None
        self.api_key_id: str | None = None
        self.created: dict[str, Any] = {}
        self.suffix = uuid.uuid4().hex[:8]

    def login(self, email: str, password: str) -> tuple[int, dict]:
        r = self.client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": password},
        )
        body: dict = {}
        try:
            body = r.json()
        except Exception:
            body = {"raw": r.text[:200]}
        return r.status_code, body

    def ensure_admin(self) -> None:
        if self.admin_token:
            return
        code, body = self.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        if code != 200 or "access_token" not in body:
            raise RuntimeError(f"Admin login failed: {code} {body}")
        self.admin_token = body["access_token"]
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"}
        if self.edition == "enterprise":
            self.ensure_harness_org()

    def ensure_harness_org(self) -> None:
        """Ensure a default organisation exists for write-scoped enterprise runs.

        Under TENANT_ISOLATION_MODE=organization, editors without an organisation
        receive 403 on catalogue creates. The community pass hides that; the
        enterprise pass must bootstrap fixtures instead of skipping.

        Platform admin is also assigned into the harness org so admin-created
        catalogue rows stamp ``organization_id`` (otherwise editors see 404 on
        tenant-scoped module package routes).
        """
        if self.created.get("harness_org_id"):
            return
        slug = f"ft-harness-{self.suffix}"
        r = self.client.post(
            "/api/v1/enterprise/organizations",
            headers=self.admin_headers,
            json={"name": f"FT Harness {self.suffix}", "slug": slug},
        )
        if r.status_code in (200, 201):
            self.created["harness_org_id"] = r.json()["id"]
        else:
            # Fall back to first listed org
            lst = self.client.get("/api/v1/enterprise/organizations", headers=self.admin_headers)
            if lst.status_code == 200:
                rows = lst.json()
                if isinstance(rows, dict):
                    rows = rows.get("items") or []
                if rows:
                    self.created["harness_org_id"] = rows[0]["id"]
        org_id = self.created.get("harness_org_id")
        if not org_id:
            return
        me = self.client.get("/api/v1/auth/me", headers=self.admin_headers)
        if me.status_code == 200:
            uid = me.json().get("id")
            if uid and me.json().get("organization_id") != org_id:
                self._assign_org(uid)

    def _assign_org(self, user_id: str) -> None:
        org_id = self.created.get("harness_org_id")
        if not org_id or not user_id:
            return
        self.client.patch(
            f"/api/v1/enterprise/users/{user_id}",
            headers=self.admin_headers,
            json={"organization_id": org_id},
        )

    def ensure_viewer(self) -> None:
        if self.viewer_token:
            return
        self.ensure_admin()
        email = f"viewer_{self.suffix}@example.com"
        r = self.client.post(
            "/api/v1/auth/register",
            headers=self.admin_headers,
            json={
                "email": email,
                "password": "ViewerPass123!",
                "role": "viewer",
                "full_name": "FT Viewer",
            },
        )
        if r.status_code in (200, 201):
            self._assign_org(r.json().get("id"))
        code, body = self.login(email, "ViewerPass123!")
        if code != 200:
            raise RuntimeError(f"Viewer login failed: {code} {body}")
        self.viewer_token = body["access_token"]
        self.viewer_headers = {"Authorization": f"Bearer {self.viewer_token}"}
        self.created["viewer_email"] = email

    def ensure_editor(self) -> None:
        if self.editor_token:
            return
        self.ensure_admin()
        email = f"editor_{self.suffix}@example.com"
        r = self.client.post(
            "/api/v1/auth/register",
            headers=self.admin_headers,
            json={
                "email": email,
                "password": "EditorPass123!",
                "role": "editor",
                "full_name": "FT Editor",
            },
        )
        if r.status_code in (200, 201):
            self._assign_org(r.json().get("id"))
        code, body = self.login(email, "EditorPass123!")
        if code != 200:
            raise RuntimeError(f"Editor login failed: {code} {body}")
        self.editor_token = body["access_token"]
        self.editor_headers = {"Authorization": f"Bearer {self.editor_token}"}
        self.created["editor_email"] = email


def ok(msg: str) -> Result:
    return "Pass", msg


def fail(msg: str) -> Result:
    return "Fail", msg


def skip(msg: str) -> Result:
    """A runner executed and deliberately declined to assert.

    Reserved for cases that need an external dependency we cannot provide in this
    environment: an identity provider, MLflow, a real browser session, an e-mail
    token, or an Enterprise licence. Name that dependency in ``msg``. A case with
    no runner at all is Not Run, not Skipped.
    """
    return "Skipped", msg


def not_run(msg: str) -> Result:
    """No runner exists for this case, so nothing was asserted either way."""
    return "Not Run", msg


def not_applicable(msg: str) -> Result:
    """The catalogue excludes this case from the current edition pass."""
    return "Not Applicable", msg


def blocked(msg: str) -> Result:
    return "Blocked", msg


def items(data: Any) -> list:
    """Unwrap a Page envelope or return the raw list unchanged."""
    if isinstance(data, dict) and "items" in data:
        return data["items"]
    return data


def expect_status(r: httpx.Response, *codes: int, note: str = "") -> Result:
    if r.status_code in codes:
        snippet = (r.text or "")[:180].replace("\n", " ")
        return ok(f"HTTP {r.status_code}. {note} {snippet}".strip())
    return fail(f"Expected {codes}, got {r.status_code}: {(r.text or '')[:240]}")


def enterprise_skip(ctx: Ctx, feature: str) -> Result | None:
    if ctx.edition != "enterprise":
        return skip(f"Requires Enterprise edition; current={ctx.edition}. Feature: {feature}")
    return None


def build_runners(ctx: Ctx) -> dict[str, Callable[[], Result]]:
    c = ctx.client

    def registry_list(path: str) -> Result:
        ctx.ensure_admin()
        r = c.get(path, headers=ctx.admin_headers, params={"skip": 0, "limit": 20})
        if r.status_code != 200:
            return fail(f"{path} -> {r.status_code} {r.text[:200]}")
        data = r.json()
        lst = items(data)
        if not isinstance(lst, list):
            return fail(f"Expected list or envelope, got {type(data)}")
        return ok(f"{len(lst)} items")

    def registry_create(path: str, payload: dict, key: str) -> Result:
        ctx.ensure_editor()
        r = c.post(path, headers=ctx.editor_headers, json=payload)
        if r.status_code not in (200, 201):
            return fail(f"create failed {r.status_code}: {r.text[:240]}")
        body = r.json()
        ctx.created[key] = body
        return ok(f"created id={body.get('id')} name={body.get('name')}")

    def own_asset(path: str, payload: dict, key: str | None = None) -> tuple[dict | None, Result | None]:
        """Create a dedicated asset so the caller does not depend on catalogue order."""
        ctx.ensure_editor()
        r = c.post(path, headers=ctx.editor_headers, json=payload)
        if r.status_code not in (200, 201):
            return None, fail(f"create {path} {r.status_code}: {r.text[:240]}")
        body = r.json()
        if key:
            ctx.created[key] = body
        return body, None

    def registry_get(path_tpl: str, key: str) -> Result:
        ctx.ensure_admin()
        item = ctx.created.get(key)
        if not item:
            base = path_tpl.split("/{")[0]
            lst = c.get(base, headers=ctx.admin_headers, params={"limit": 1})
            lst_items = items(lst.json()) if lst.status_code == 200 else []
            if lst_items:
                item = lst_items[0]
                ctx.created[key] = item
            else:
                seed = {
                    "model": ("/api/v1/models", {"name": f"get-model-{ctx.suffix}-{uuid.uuid4().hex[:6]}"}),
                    "dataset": ("/api/v1/datasets", {"name": f"get-dst-{ctx.suffix}-{uuid.uuid4().hex[:6]}"}),
                    "prompt": (
                        "/api/v1/prompts",
                        {"name": f"get-prm-{ctx.suffix}-{uuid.uuid4().hex[:6]}"},
                    ),
                    "tool": ("/api/v1/tools", {"name": f"get-tool-{ctx.suffix}-{uuid.uuid4().hex[:6]}"}),
                    "artifact": ("/api/v1/artifacts", {"name": f"get-art-{ctx.suffix}-{uuid.uuid4().hex[:6]}"}),
                    "application": (
                        "/api/v1/applications",
                        {"name": f"get-app-{ctx.suffix}-{uuid.uuid4().hex[:6]}"},
                    ),
                }.get(key)
                if not seed:
                    return fail(f"no {key} to GET and no seed payload for {base}")
                item, err = own_asset(seed[0], seed[1], key)
                if err:
                    return err
        rid = item["id"]
        r = c.get(path_tpl.format(id=rid), headers=ctx.admin_headers)
        return expect_status(r, 200, note=f"id={rid}")

    def registry_viewer_cannot_create(path: str, payload: dict) -> Result:
        ctx.ensure_viewer()
        r = c.post(path, headers=ctx.viewer_headers, json=payload)
        return expect_status(r, 403, 401)

    runners: dict[str, Callable[[], Result]] = {}

    # --- Platform ---
    runners["PLT-001"] = lambda: expect_status(
        c.get("/api/health"), 200
    ) if c.get("/api/health").status_code != 200 else (
        ok(c.get("/api/health").text)
        if '"status":"ok"' in c.get("/api/health").text
        and "ai-hub-api" in c.get("/api/health").text
        else fail(c.get("/api/health").text)
    )

    def plt001() -> Result:
        r = c.get("/api/health")
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text}")
        j = r.json()
        if j.get("status") == "ok" and j.get("service") == "ai-hub-api":
            return ok(json.dumps(j))
        return fail(json.dumps(j))

    runners["PLT-001"] = plt001

    def plt002() -> Result:
        r = c.get("/api/health/ready")
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text}")
        return ok(r.text[:200])

    runners["PLT-002"] = plt002
    runners["PLT-003"] = lambda: skip(
        "Destructive: would require stopping Postgres; not run against live stack"
    )

    def plt004() -> Result:
        r = c.get("/api/v1/edition")
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text}")
        j = r.json()
        ctx.edition = j.get("edition", "unknown")
        if ctx.edition in ("community", "enterprise"):
            return ok(json.dumps(j))
        return fail(json.dumps(j))

    runners["PLT-004"] = plt004

    def plt005() -> Result:
        r = c.get("/metrics")
        if r.status_code == 200 and ("http_" in r.text or "# HELP" in r.text):
            return ok("Prometheus metrics present")
        return skip(f"Metrics not enabled in this deployment (HTTP {r.status_code})")

    runners["PLT-005"] = plt005

    def plt006() -> Result:
        evidence_path = os.environ.get("AHUB_PLT006_DISABLED_EVIDENCE", "")
        if not evidence_path:
            return fail("AHUB_PLT006_DISABLED_EVIDENCE was not provided")
        try:
            evidence = json.loads(Path(evidence_path).read_text())
        except (OSError, json.JSONDecodeError) as exc:
            return fail(f"invalid disabled-metrics evidence: {exc}")
        if evidence.get("metrics_enabled") is not False:
            return fail(f"evidence did not assert metrics disabled: {evidence}")
        if evidence.get("status") != 404:
            return fail(
                "metrics-disabled preflight expected HTTP 404, "
                f"got {evidence.get('status')}"
            )
        return ok(
            f"metrics absent when disabled in {evidence.get('pass')} "
            "(HTTP 404)"
        )

    runners["PLT-006"] = plt006

    def plt007() -> Result:
        ctx.ensure_admin()
        r1 = c.post("/api/v1/demo/seed", headers=ctx.admin_headers)
        r2 = c.post("/api/v1/demo/seed", headers=ctx.admin_headers)
        if r1.status_code == 200 and r2.status_code == 200:
            return ok(f"seed1={r1.status_code} seed2={r2.status_code} body={r2.text[:120]}")
        return fail(f"seed1={r1.status_code} {r1.text[:120]}; seed2={r2.status_code} {r2.text[:120]}")

    runners["PLT-007"] = plt007

    def plt008() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/dashboard/stats", headers=ctx.admin_headers)
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text}")
        j = r.json()
        if all(isinstance(j.get(k), int) and j.get(k) >= 0 for k in ("models", "datasets", "prompts")):
            return ok(json.dumps(j))
        return fail(json.dumps(j))

    runners["PLT-008"] = plt008

    # --- Auth ---
    def auth001() -> Result:
        r = c.post(
            "/api/v1/auth/login",
            data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text}")
        j = r.json()
        cookie = r.headers.get("set-cookie", "")
        if "access_token" in j or "auth_token" in cookie:
            ctx.admin_token = j.get("access_token") or ctx.admin_token
            if ctx.admin_token:
                ctx.admin_headers = {"Authorization": f"Bearer {ctx.admin_token}"}
            return ok(f"token={bool(j.get('access_token'))}; set-cookie={'auth_token' in cookie}")
        return fail(str(j))

    runners["AUTH-001"] = auth001

    def auth002() -> Result:
        r = c.post(
            "/api/v1/auth/login",
            data={"username": ADMIN_EMAIL, "password": "wrong-password"},
        )
        return expect_status(r, 401)

    runners["AUTH-002"] = auth002

    def auth003() -> Result:
        ctx.ensure_admin()
        # use a fresh login so we can logout without killing shared admin token permanently
        code, body = ctx.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        if code != 200:
            return fail(f"login for logout test failed: {code}")
        h = {"Authorization": f"Bearer {body['access_token']}"}
        r = c.post("/api/v1/auth/logout", headers=h)
        if r.status_code not in (200, 204):
            return fail(f"logout={r.status_code} {r.text[:100]}")
        me_cookie = c.get("/api/v1/auth/me")
        if me_cookie.status_code != 401:
            return fail(
                "post-logout cookie request was not rejected: "
                f"expected 401, got {me_cookie.status_code}"
            )
        me_bearer = c.get("/api/v1/auth/me", headers=h)
        if me_bearer.status_code != 401:
            return fail(
                "post-logout bearer request was not rejected: "
                f"expected 401, got {me_bearer.status_code}"
            )
        return ok(
            f"logout={r.status_code}; cookie_me={me_cookie.status_code}; "
            f"bearer_me={me_bearer.status_code}"
        )

    runners["AUTH-003"] = auth003

    def auth004() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/auth/me", headers=ctx.admin_headers)
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text}")
        j = r.json()
        if j.get("email") and j.get("role"):
            return ok(json.dumps({k: j.get(k) for k in ("email", "role", "organization_id", "id")}))
        return fail(json.dumps(j))

    runners["AUTH-004"] = auth004

    def auth005() -> Result:
        ctx.ensure_admin()
        email = f"reg_{ctx.suffix}@example.com"
        r = c.post(
            "/api/v1/auth/register",
            headers=ctx.admin_headers,
            json={
                "email": email,
                "password": "RegPass123!",
                "role": "viewer",
                "full_name": "Registered User",
            },
        )
        if r.status_code in (200, 201):
            ctx.created["registered_email"] = email
            return ok(f"created {email}")
        return fail(f"{r.status_code} {r.text[:200]}")

    runners["AUTH-005"] = auth005

    def auth006() -> Result:
        ctx.ensure_viewer()
        r = c.post(
            "/api/v1/auth/register",
            headers=ctx.viewer_headers,
            json={
                "email": f"badreg_{ctx.suffix}@example.com",
                "password": "BadReg123!",
                "role": "viewer",
                "full_name": "Nope",
            },
        )
        return expect_status(r, 403)

    runners["AUTH-006"] = auth006

    def auth007() -> Result:
        # admin@localhost may fail email validators; use a RFC-like address
        r = c.post("/api/v1/auth/forgot-password", json={"email": "admin@example.com"})
        if r.status_code == 200:
            j = r.json()
            if j.get("status") == "ok" or "status" in j:
                return ok(json.dumps(j))
            return ok(r.text[:200])
        return fail(f"{r.status_code} {r.text[:200]}")

    runners["AUTH-007"] = auth007
    runners["AUTH-008"] = lambda: skip(
        "Needs one-time email reset token; SMTP not configured (smtp_configured=false)"
    )

    def auth009() -> Result:
        ctx.ensure_admin()
        # wrong current password should fail without changing admin password
        r = c.post(
            "/api/v1/auth/change-password",
            headers=ctx.admin_headers,
            json={"current_password": "not-the-password", "new_password": "NewPass123!"},
        )
        return expect_status(r, 400, 401)

    runners["AUTH-009"] = auth009

    def auth010() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/auth/users", headers=ctx.admin_headers)
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text[:200]}")
        if isinstance(r.json(), list):
            return ok(f"{len(r.json())} users")
        return fail(r.text[:200])

    runners["AUTH-010"] = auth010

    # --- API keys ---
    def key001() -> Result:
        ctx.ensure_admin()
        key_name = f"ft-{ctx.suffix}-{uuid.uuid4().hex[:6]}"
        r = c.post(
            "/api/v1/auth/api-keys",
            headers=ctx.admin_headers,
            json={"name": key_name, "expires_days": 7},
        )
        # body schema may vary
        if r.status_code not in (200, 201):
            r = c.post(
                "/api/v1/auth/api-keys",
                headers=ctx.admin_headers,
                json={"name": key_name},
            )
        if r.status_code not in (200, 201):
            return fail(f"{r.status_code} {r.text[:240]}")
        j = r.json()
        ctx.api_key = j.get("key") or j.get("api_key") or j.get("secret") or j.get("plaintext")
        ctx.api_key_id = j.get("id")
        if not ctx.api_key:
            return fail(f"No plaintext key in response: {j}")
        return ok(f"id={ctx.api_key_id}; key_prefix={ctx.api_key[:8]}...")

    runners["KEY-001"] = key001

    def key002() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/auth/api-keys", headers=ctx.admin_headers)
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text[:200]}")
        items = r.json()
        text = json.dumps(items)
        if ctx.api_key and ctx.api_key in text:
            return fail("Full secret appears in list response")
        return ok(f"{len(items)} keys; secrets masked")

    runners["KEY-002"] = key002

    def key003() -> Result:
        # Mint a dedicated key so KEY-004 revoke cannot poison this case under shuffle.
        minted = key001()
        if minted[0] != "Pass" or not ctx.api_key:
            return fail(f"could not mint API key for KEY-003: {minted[1]}")
        r = c.get("/api/v1/models", headers={"X-API-Key": ctx.api_key}, params={"limit": 5})
        return expect_status(r, 200)

    runners["KEY-003"] = key003

    def key004() -> Result:
        ctx.ensure_admin()
        # Own key to revoke; do not depend on KEY-001/003 order.
        minted = key001()
        if minted[0] != "Pass" or not ctx.api_key_id or not ctx.api_key:
            return fail(f"could not mint API key for KEY-004: {minted[1]}")
        key, kid = ctx.api_key, ctx.api_key_id
        r = c.delete(f"/api/v1/auth/api-keys/{kid}", headers=ctx.admin_headers)
        if r.status_code not in (200, 204):
            return fail(f"delete failed {r.status_code} {r.text[:160]}")
        # ensure_admin() left the auth_token cookie set on this shared client;
        # clear it so the request below is authenticated by the revoked API
        # key alone, not silently waved through by the leftover admin cookie.
        c.cookies.clear()
        r2 = c.get("/api/v1/models", headers={"X-API-Key": key}, params={"limit": 1})
        return expect_status(r2, 401)

    runners["KEY-004"] = key004

    # --- Registries ---
    name = f"ft-model-{ctx.suffix}"

    runners["MOD-001"] = lambda: registry_list("/api/v1/models")
    runners["MOD-002"] = lambda: registry_create(
        "/api/v1/models",
        {
            "name": name,
            "description": "Functional test model",
            "tags": ["ft", "manual"],
        },
        "model",
    )
    runners["MOD-003"] = lambda: registry_get("/api/v1/models/{id}", "model")
    runners["MOD-004"] = lambda: registry_viewer_cannot_create(
        "/api/v1/models",
        {"name": f"viewer-model-{ctx.suffix}", "description": "nope"},
    )

    runners["DST-001"] = lambda: registry_list("/api/v1/datasets")
    runners["DST-002"] = lambda: registry_create(
        "/api/v1/datasets",
        {"name": f"ft-dataset-{ctx.suffix}", "description": "FT dataset", "tags": ["ft"]},
        "dataset",
    )
    runners["DST-003"] = lambda: registry_get("/api/v1/datasets/{id}", "dataset")
    runners["DST-004"] = lambda: registry_viewer_cannot_create(
        "/api/v1/datasets",
        {"name": f"viewer-ds-{ctx.suffix}", "description": "nope"},
    )

    runners["PRM-001"] = lambda: registry_list("/api/v1/prompts")
    runners["PRM-002"] = lambda: registry_create(
        "/api/v1/prompts",
        {
            "name": f"ft-prompt-{ctx.suffix}",
            "description": "FT prompt",
            "tags": ["ft"],
        },
        "prompt",
    )
    runners["PRM-003"] = lambda: registry_get("/api/v1/prompts/{id}", "prompt")
    runners["PRM-004"] = lambda: registry_viewer_cannot_create(
        "/api/v1/prompts",
        {"name": f"viewer-prm-{ctx.suffix}"},
    )

    runners["APP-001"] = lambda: registry_list("/api/v1/applications")
    runners["APP-002"] = lambda: registry_create(
        "/api/v1/applications",
        {"name": f"ft-app-{ctx.suffix}", "description": "FT app", "tags": ["ft"]},
        "application",
    )
    runners["APP-003"] = lambda: registry_get("/api/v1/applications/{id}", "application")
    runners["APP-004"] = lambda: registry_viewer_cannot_create(
        "/api/v1/applications",
        {"name": f"viewer-app-{ctx.suffix}", "description": "nope"},
    )

    runners["TLS-001"] = lambda: registry_list("/api/v1/tools")
    runners["TLS-002"] = lambda: registry_create(
        "/api/v1/tools",
        {"name": f"ft-tool-{ctx.suffix}", "description": "FT tool", "tags": ["ft"]},
        "tool",
    )
    runners["TLS-003"] = lambda: registry_get("/api/v1/tools/{id}", "tool")
    runners["TLS-004"] = lambda: registry_viewer_cannot_create(
        "/api/v1/tools",
        {"name": f"viewer-tool-{ctx.suffix}", "description": "nope"},
    )

    runners["ART-001"] = lambda: registry_list("/api/v1/artifacts")
    runners["ART-002"] = lambda: registry_create(
        "/api/v1/artifacts",
        {"name": f"ft-artifact-{ctx.suffix}", "description": "FT artifact", "tags": ["ft"]},
        "artifact",
    )
    runners["ART-003"] = lambda: registry_get("/api/v1/artifacts/{id}", "artifact")
    runners["ART-004"] = lambda: registry_viewer_cannot_create(
        "/api/v1/artifacts",
        {"name": f"viewer-art-{ctx.suffix}", "description": "nope"},
    )

    def mod005() -> Result:
        tag = uuid.uuid4().hex[:8]
        m, err = own_asset(
            "/api/v1/models",
            {"name": f"ft-mod005-{ctx.suffix}-{tag}", "description": "MOD-005 own model"},
        )
        if err:
            return err
        r = c.post(
            f"/api/v1/models/{m['id']}/versions",
            headers=ctx.editor_headers,
            json={"version": f"1.0.{tag}", "changelog": "ft"},
        )
        return expect_status(r, 200, 201)

    runners["MOD-005"] = mod005

    def dst005() -> Result:
        tag = uuid.uuid4().hex[:8]
        d, err = own_asset(
            "/api/v1/datasets",
            {"name": f"ft-dst005-{ctx.suffix}-{tag}", "description": "DST-005 own dataset"},
        )
        if err:
            return err
        r = c.post(
            f"/api/v1/datasets/{d['id']}/versions",
            headers=ctx.editor_headers,
            json={"version": f"1.0.{tag}", "changelog": "ft"},
        )
        return expect_status(r, 200, 201)

    runners["DST-005"] = dst005

    def prm005() -> Result:
        tag = uuid.uuid4().hex[:8]
        p, err = own_asset(
            "/api/v1/prompts",
            {"name": f"ft-prm005-{ctx.suffix}-{tag}"},
        )
        if err:
            return err
        r = c.post(
            f"/api/v1/prompts/{p['id']}/versions",
            headers=ctx.editor_headers,
            json={"version": f"1.0.{tag}", "template": "Hello {{name}} v2"},
        )
        return expect_status(r, 200, 201)

    runners["PRM-005"] = prm005

    def prm006() -> Result:
        tag = uuid.uuid4().hex[:8]
        p, err = own_asset(
            "/api/v1/prompts",
            {"name": f"ft-prm006-{ctx.suffix}-{tag}"},
        )
        if err:
            return err
        ver = c.post(
            f"/api/v1/prompts/{p['id']}/versions",
            headers=ctx.editor_headers,
            json={"version": f"1.0.{tag}", "template": "Hello {{name}} v2"},
        )
        if ver.status_code not in (200, 201):
            return fail(f"seed prompt version {ver.status_code} {ver.text[:160]}")
        r = c.post(
            f"/api/v1/prompts/{p['id']}/preview",
            headers=ctx.editor_headers,
            json={"variables": {"name": "World"}},
        )
        return expect_status(r, 200)

    runners["PRM-006"] = prm006

    def app005() -> Result:
        ctx.ensure_editor()
        created = c.post(
            "/api/v1/applications",
            headers=ctx.editor_headers,
            json={"name": f"ft-app-del-{ctx.suffix}-{uuid.uuid4().hex[:6]}", "description": "delete me"},
        )
        if created.status_code not in (200, 201):
            return fail(f"create application {created.status_code} {created.text[:160]}")
        aid = created.json()["id"]
        ctx.ensure_admin()
        r = c.delete(f"/api/v1/applications/{aid}", headers=ctx.admin_headers)
        return expect_status(r, 200, 204)

    runners["APP-005"] = app005

    def tls005() -> Result:
        tag = uuid.uuid4().hex[:8]
        t, err = own_asset(
            "/api/v1/tools",
            {"name": f"ft-tls005-{ctx.suffix}-{tag}", "description": "TLS-005 own tool"},
        )
        if err:
            return err
        r = c.patch(
            f"/api/v1/tools/{t['id']}",
            headers=ctx.editor_headers,
            json={"description": "patched by FT"},
        )
        return expect_status(r, 200)

    runners["TLS-005"] = tls005

    def art005() -> Result:
        tag = uuid.uuid4().hex[:8]
        a, err = own_asset(
            "/api/v1/artifacts",
            {"name": f"ft-art005-{ctx.suffix}-{tag}", "description": "ART-005 own artifact"},
        )
        if err:
            return err
        files = {"file": ("ft.txt", b"functional-test-bytes", "text/plain")}
        r = c.post(
            f"/api/v1/artifacts/{a['id']}/upload",
            headers=ctx.editor_headers,
            files=files,
        )
        if r.status_code not in (200, 201):
            # alternate route
            r = c.post(
                f"/api/v1/artifacts/{a['id']}/file",
                headers=ctx.editor_headers,
                files=files,
            )
        return expect_status(r, 200, 201)

    runners["ART-005"] = art005

    def art006() -> Result:
        ctx.ensure_editor()
        created = c.post(
            "/api/v1/artifacts",
            headers=ctx.editor_headers,
            json={"name": f"ft-art-dl-{ctx.suffix}-{uuid.uuid4().hex[:6]}", "tags": ["ft"]},
        )
        if created.status_code not in (200, 201):
            return fail(f"create artifact {created.status_code} {created.text[:160]}")
        a = created.json()
        up = c.post(
            f"/api/v1/artifacts/{a['id']}/upload",
            headers=ctx.editor_headers,
            files={"file": ("ft.txt", b"functional-test-bytes", "text/plain")},
        )
        if up.status_code not in (200, 201):
            up = c.post(
                f"/api/v1/artifacts/{a['id']}/file",
                headers=ctx.editor_headers,
                files={"file": ("ft.txt", b"functional-test-bytes", "text/plain")},
            )
        if up.status_code not in (200, 201):
            return fail(f"upload artifact {up.status_code} {up.text[:160]}")
        ctx.ensure_admin()
        r = c.get(f"/api/v1/artifacts/{a['id']}/download-url", headers=ctx.admin_headers)
        if r.status_code not in (200,):
            r = c.get(f"/api/v1/artifacts/{a['id']}/download", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["ART-006"] = art006

    def mod006() -> Result:
        tag = uuid.uuid4().hex[:8]
        m, err = own_asset(
            "/api/v1/models",
            {"name": f"ft-mod006-{ctx.suffix}-{tag}", "description": "before patch"},
        )
        if err:
            return err
        r = c.patch(
            f"/api/v1/models/{m['id']}",
            headers=ctx.editor_headers,
            json={"description": "patched", "tags": ["ft", "patched"]},
        )
        return expect_status(r, 200)

    runners["MOD-006"] = mod006

    # --- Search / discovery ---
    def srch001() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/search", headers=ctx.admin_headers, params={"q": "model", "limit": 20})
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text[:200]}")
        return ok(f"{len(r.json())} results")

    runners["SRCH-001"] = srch001

    def srch002() -> Result:
        ctx.ensure_admin()
        r = c.get(
            "/api/v1/search",
            headers=ctx.admin_headers,
            params={"q": "fraud", "semantic": "true", "limit": 10},
        )
        if r.status_code == 200:
            return ok(f"semantic search HTTP 200; {len(r.json())} results")
        return skip(f"Semantic search unavailable: {r.status_code} {r.text[:160]}")

    runners["SRCH-002"] = srch002

    def srch003() -> Result:
        ctx.ensure_editor()
        name = f"filtered-model-{ctx.suffix}"
        created = c.post(
            "/api/v1/models",
            headers=ctx.editor_headers,
            json={"name": name, "description": "SRCH-003 filter sentinel"},
        )
        if created.status_code not in (200, 201):
            return fail(f"seed model failed: {created.status_code} {created.text[:200]}")
        r = c.get(
            "/api/v1/search",
            headers=ctx.editor_headers,
            params={"q": name, "asset_type": "model", "limit": 20},
        )
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text[:200]}")
        search_items = r.json()
        if not search_items:
            return fail("asset_type=model search returned an empty collection")
        if not any(item.get("id") == created.json().get("id") for item in search_items):
            return fail(f"seed model absent from filtered results: {search_items[:3]}")
        bad = [
            item
            for item in search_items
            if item.get("asset_type") not in ("model", "models")
        ]
        if bad:
            return fail(f"asset_type filter leaked mismatched results: {bad[:3]}")
        return ok(f"{len(search_items)} model result(s), including seed {name}")

    runners["SRCH-003"] = srch003

    for tid, path in [
        ("DISC-001", "/api/v1/discovery/trending"),
        ("DISC-002", "/api/v1/discovery/recent"),
        ("DISC-003", "/api/v1/discovery/featured"),
    ]:

        def make(p=path) -> Callable[[], Result]:
            def _() -> Result:
                ctx.ensure_admin()
                r = c.get(p, headers=ctx.admin_headers, params={"limit": 6})
                return expect_status(r, 200)

            return _

        runners[tid] = make()

    def disc004() -> Result:
        ctx.ensure_admin()
        m = ctx.created.get("model")
        if not m:
            lst = c.get("/api/v1/models", headers=ctx.admin_headers, params={"limit": 1})
            lst_items = items(lst.json()) if lst.status_code == 200 else []
            if lst_items:
                m = lst_items[0]
            else:
                m, err = own_asset(
                    "/api/v1/models",
                    {"name": f"ft-disc004-{ctx.suffix}-{uuid.uuid4().hex[:6]}"},
                )
                if err:
                    return err
        r = c.get(
            "/api/v1/discovery/recommendations",
            headers=ctx.admin_headers,
            params={"asset_type": "model", "asset_id": m["id"]},
        )
        return expect_status(r, 200)

    runners["DISC-004"] = disc004

    def disc005() -> Result:
        ctx.ensure_admin()
        r = c.post(
            "/api/v1/discovery/assist",
            headers=ctx.admin_headers,
            json={"question": "fraud model"},
        )
        if r.status_code == 200:
            return ok(r.text[:200])
        return skip(f"Assist unavailable: {r.status_code} {r.text[:160]}")

    runners["DISC-005"] = disc005

    def ss001() -> Result:
        ctx.ensure_admin()
        r = c.post(
            "/api/v1/saved-searches",
            headers=ctx.admin_headers,
            json={
                "name": f"ft-ss-{ctx.suffix}",
                "query": "fraud",
                "params": {"q": "fraud", "asset_type": "model"},
            },
        )
        if r.status_code not in (200, 201):
            r = c.post(
                "/api/v1/saved-searches",
                headers=ctx.admin_headers,
                json={"name": f"ft-ss-{ctx.suffix}", "params": {"q": "fraud"}},
            )
        if r.status_code not in (200, 201):
            return fail(f"create {r.status_code} {r.text[:200]}")
        sid = r.json().get("id")
        lst = c.get("/api/v1/saved-searches", headers=ctx.admin_headers)
        if lst.status_code != 200:
            return fail(f"list {lst.status_code} {lst.text[:200]}")
        d = c.delete(f"/api/v1/saved-searches/{sid}", headers=ctx.admin_headers)
        if d.status_code not in (200, 204):
            return fail(f"delete {d.status_code} {d.text[:160]}")
        return ok(f"created+listed+deleted id={sid}")

    runners["SS-001"] = ss001

    # --- Modules ---
    def modu001() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/modules", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["MODU-001"] = modu001

    def modu002() -> Result:
        # Create under the harness org (editor) so package routes stay tenant-visible.
        ctx.ensure_editor()
        r = c.post(
            "/api/v1/modules",
            headers=ctx.editor_headers,
            json={
                "name": f"ft-mod-{ctx.suffix}-{uuid.uuid4().hex[:6]}",
                "description": "FT module",
            },
        )
        if r.status_code not in (200, 201):
            return fail(f"module create {r.status_code} {r.text[:200]}")
        mod = r.json()
        ctx.created["module"] = mod
        rv = c.post(
            f"/api/v1/modules/{mod['id']}/versions",
            headers=ctx.editor_headers,
            json={"version": "0.1.0", "changelog": "ft"},
        )
        if rv.status_code not in (200, 201):
            return fail(f"version create {rv.status_code} {rv.text[:200]}")
        ctx.created["module_version"] = rv.json()
        return ok(
            f"module={mod['id']} version={rv.json().get('id')} "
            f"status={rv.json().get('publish_status')}"
        )

    runners["MODU-002"] = modu002

    def modu003() -> Result:
        ctx.ensure_editor()
        mod = ctx.created.get("module")
        ver = ctx.created.get("module_version")
        if not mod or not ver:
            seeded = modu002()
            if seeded[0] != "Pass":
                return fail(f"seed module for MODU-003: {seeded[1]}")
            mod = ctx.created.get("module")
            ver = ctx.created.get("module_version")
        if not mod or not ver:
            return fail("No module/version after seed")
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            info = tarfile.TarInfo(name="README.md")
            data = b"# FT module\n"
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        buf.seek(0)
        r = c.post(
            f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/upload",
            headers=ctx.editor_headers,
            files={"file": ("pkg.tgz", buf.getvalue(), "application/gzip")},
        )
        return expect_status(r, 200, 201)

    runners["MODU-003"] = modu003

    def modu004() -> Result:
        ctx.ensure_admin()
        mod = ctx.created.get("module")
        ver = ctx.created.get("module_version")
        if not mod or not ver:
            seeded = modu002()
            if seeded[0] != "Pass":
                return fail(f"seed module for MODU-004: {seeded[1]}")
            uploaded = modu003()
            if uploaded[0] != "Pass":
                return fail(f"seed upload for MODU-004: {uploaded[1]}")
            mod = ctx.created.get("module")
            ver = ctx.created.get("module_version")
        if not mod or not ver:
            return fail("No module/version after seed")
        # Approving without a package is rejected; ensure upload when prior MODU-003
        # has not run yet under shuffle.
        r = c.post(
            f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/approve",
            headers=ctx.admin_headers,
            json={},
        )
        if r.status_code == 400 and "without uploaded package" in (r.text or ""):
            uploaded = modu003()
            if uploaded[0] != "Pass":
                return fail(f"upload before approve: {uploaded[1]}")
            r = c.post(
                f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/approve",
                headers=ctx.admin_headers,
                json={},
            )
        return expect_status(r, 200)

    runners["MODU-004"] = modu004

    def modu005() -> Result:
        # Own module+version so reject does not require MODU-002 and cannot
        # collide with a neighbour's 0.2.0 tag under shuffle.
        ctx.ensure_editor()
        tag = uuid.uuid4().hex[:8]
        seeded = modu002()
        if seeded[0] != "Pass":
            return fail(f"seed module for MODU-005: {seeded[1]}")
        mod = ctx.created.get("module")
        if not mod:
            return fail("No module after seed")
        rv = c.post(
            f"/api/v1/modules/{mod['id']}/versions",
            headers=ctx.editor_headers,
            json={"version": f"0.2.{tag}", "changelog": "reject-me"},
        )
        if rv.status_code not in (200, 201):
            return fail(f"Could not create rejectable version: {rv.status_code} {rv.text[:160]}")
        vid = rv.json()["id"]
        ctx.ensure_admin()
        r = c.post(
            f"/api/v1/modules/{mod['id']}/versions/{vid}/reject",
            headers=ctx.admin_headers,
            json={"reason": "FT reject"},
        )
        return expect_status(r, 200)

    runners["MODU-005"] = modu005

    def modu006() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/modules/approvals/pending", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["MODU-006"] = modu006

    def modu007() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/modules/audit/events", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["MODU-007"] = modu007

    def modu008() -> Result:
        # Own approved module+version so reject/order of MODU-005 cannot poison download.
        ctx.ensure_editor()
        tag = uuid.uuid4().hex[:8]
        r = c.post(
            "/api/v1/modules",
            headers=ctx.editor_headers,
            json={"name": f"ft-mod-dl-{ctx.suffix}-{tag}", "description": "download"},
        )
        if r.status_code not in (200, 201):
            return fail(f"module create {r.status_code} {r.text[:160]}")
        mod = r.json()
        rv = c.post(
            f"/api/v1/modules/{mod['id']}/versions",
            headers=ctx.editor_headers,
            json={"version": "0.1.0", "changelog": "dl"},
        )
        if rv.status_code not in (200, 201):
            return fail(f"version create {rv.status_code} {rv.text[:160]}")
        ver = rv.json()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            info = tarfile.TarInfo(name="README.md")
            data = b"# dl\n"
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        buf.seek(0)
        up = c.post(
            f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/upload",
            headers=ctx.editor_headers,
            files={"file": ("pkg.tgz", buf.getvalue(), "application/gzip")},
        )
        if up.status_code not in (200, 201):
            return fail(f"upload {up.status_code} {up.text[:160]}")
        ctx.ensure_admin()
        ap = c.post(
            f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/approve",
            headers=ctx.admin_headers,
            json={},
        )
        if ap.status_code != 200:
            return fail(f"approve {ap.status_code} {ap.text[:160]}")
        r = c.get(
            f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/download-url",
            headers=ctx.admin_headers,
        )
        return expect_status(r, 200)

    runners["MODU-008"] = modu008

    def modu009() -> Result:
        ctx.ensure_editor()
        mod = ctx.created.get("module")
        ver = ctx.created.get("module_version")
        if not mod or not ver:
            seeded = modu002()
            if seeded[0] != "Pass":
                return fail(f"seed module for MODU-009: {seeded[1]}")
            mod = ctx.created.get("module")
            ver = ctx.created.get("module_version")
        if not mod or not ver:
            return fail("No module version after seed")
        r = c.patch(
            f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/supply-chain",
            headers=ctx.editor_headers,
            json={
                "sbom_json": {"bomFormat": "CycloneDX", "specVersion": "1.4"},
                "signature_b64": "ZGVhZGJlZWY=",
                "signing_key_id": "ft-key",
            },
        )
        return expect_status(r, 200)

    runners["MODU-009"] = modu009

    def modu010() -> Result:
        ctx.ensure_admin()
        mod = ctx.created.get("module")
        ver = ctx.created.get("module_version")
        if not mod or not ver:
            seeded = modu002()
            if seeded[0] != "Pass":
                return fail(f"seed module for MODU-010: {seeded[1]}")
            mod = ctx.created.get("module")
            ver = ctx.created.get("module_version")
        if not mod or not ver:
            return fail("No module version after seed")
        r = c.post(
            f"/api/v1/modules/{mod['id']}/versions/{ver['id']}/verify-signature",
            headers=ctx.admin_headers,
            json={},
        )
        if r.status_code in (200, 400, 422):
            return ok(f"HTTP {r.status_code}: {r.text[:160]}")
        return fail(f"{r.status_code} {r.text[:200]}")

    runners["MODU-010"] = modu010
    runners["MODU-011"] = lambda: skip("Requires MODULE_WEBHOOK_URL integration harness")

    def exp001() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/export/modules", headers=ctx.admin_headers, params={"format": "json"})
        return expect_status(r, 200)

    runners["EXP-001"] = exp001

    def exp002() -> Result:
        s = enterprise_skip(ctx, "compliance pack")
        if s:
            return s
        ctx.ensure_admin()
        r = c.get("/api/v1/export/compliance-pack", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["EXP-002"] = exp002

    def emb001() -> Result:
        ctx.ensure_admin()
        r = c.post("/api/v1/embed/backfill", headers=ctx.admin_headers, json={})
        if r.status_code in (200, 202):
            return ok(r.text[:200])
        return skip(f"Embed backfill unavailable/unconfigured: {r.status_code} {r.text[:160]}")

    runners["EMB-001"] = emb001

    def anl001() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/analytics/events", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["ANL-001"] = anl001

    def anl002() -> Result:
        ctx.ensure_admin()
        r = c.get(
            "/api/v1/analytics/top-assets",
            headers=ctx.admin_headers,
            params={"event_type": "view", "limit": 5},
        )
        return expect_status(r, 200)

    runners["ANL-002"] = anl002

    def anl003() -> Result:
        s = enterprise_skip(ctx, "org dashboard")
        if s:
            # On community, GATE-003 covers 403; treat expected commercial gate as skip for ENT analytics
            ctx.ensure_admin()
            r = c.get("/api/v1/analytics/org-dashboard", headers=ctx.admin_headers)
            if r.status_code == 403:
                return skip("Enterprise feature gated (403) on community")
            return s
        ctx.ensure_admin()
        r = c.get("/api/v1/analytics/org-dashboard", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["ANL-003"] = anl003

    def obs001() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/observability/runtime", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["OBS-001"] = obs001

    def obs002() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/observability/alert-hints", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["OBS-002"] = obs002
    runners["OBS-003"] = lambda: skip("Requires Alertmanager/PagerDuty credentials")

    # --- Enterprise / governance / audit: skip on community ---
    def ent_generic(path: str, method: str = "GET", **kwargs: Any) -> Result:
        s = enterprise_skip(ctx, path)
        if s:
            return s
        ctx.ensure_admin()
        r = c.request(method, path, headers=ctx.admin_headers, **kwargs)
        return expect_status(r, 200, 201, 204)

    runners["ENT-001"] = lambda: (
        enterprise_skip(ctx, "organizations CRUD")
        or expect_status(
            c.get("/api/v1/enterprise/organizations", headers=(ctx.ensure_admin() or ctx.admin_headers)),
            200,
        )
    )

    def ent001() -> Result:
        s = enterprise_skip(ctx, "organizations CRUD")
        if s:
            return s
        ctx.ensure_admin()
        r = c.get("/api/v1/enterprise/organizations", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["ENT-001"] = ent001
    runners["ENT-002"] = lambda: enterprise_skip(ctx, "assign user organization") or skip("Needs org fixtures")
    runners["ENT-003"] = lambda: enterprise_skip(ctx, "project CRUD") or skip("Needs enterprise org/project fixtures")
    runners["ENT-004"] = lambda: enterprise_skip(ctx, "org policy") or skip("Needs org id")
    runners["ENT-005"] = lambda: enterprise_skip(ctx, "integration source") or skip("Needs enterprise fixtures")
    runners["ENT-006"] = lambda: skip("Requires MLflow sync harness")
    runners["ENT-007"] = lambda: enterprise_skip(ctx, "cross-org isolation") or skip(
        "Needs two organizations"
    )
    runners["ENT-008"] = lambda: enterprise_skip(ctx, "external catalog") or skip("Needs integration source")
    runners["ENT-009"] = lambda: enterprise_skip(ctx, "compliance pack role gate") or skip(
        "Needs enterprise role matrix"
    )

    def aud001() -> Result:
        # Audit list exists even on this community build
        ctx.ensure_admin()
        r = c.get("/api/v1/audit/events", headers=ctx.admin_headers)
        return expect_status(r, 200)

    runners["AUD-001"] = aud001

    def aud002() -> Result:
        # CEF / SIEM export is Commercial; Community must see a clear 403.
        ctx.ensure_admin()
        r = c.get("/api/v1/audit/export/cef", headers=ctx.admin_headers)
        if ctx.edition == "community":
            return expect_status(r, 403)
        return expect_status(r, 200)

    runners["AUD-002"] = aud002

    def aud003() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/audit/export/pdf", headers=ctx.admin_headers)
        if ctx.edition == "community":
            return expect_status(r, 403)
        if r.status_code == 200:
            return ok("PDF export available")
        return skip(f"PDF export optional/unavailable: {r.status_code}")

    runners["AUD-003"] = aud003
    runners["AUD-004"] = lambda: skip("Destructive prune not run against shared local DB")

    for tid, feature in [
        ("GOV-001", "cross-tenant grant CRUD"),
        ("GOV-002", "legal hold"),
        ("GOV-003", "catalog retention"),
        ("GOV-004", "catalog approval patch"),
        ("GOV-005", "list retention policies"),
        ("GOV-006", "upsert retention policy"),
        ("GOV-007", "revoke cross-tenant grant"),
        ("GOV-008", "list legal holds"),
        ("POL-001", "blocked license policy"),
        ("POL-002", "sensitivity policy"),
        ("PRJ-001", "project-scoped visibility"),
        ("QUO-001", "org catalog quota"),
    ]:
        runners[tid] = (lambda f=feature: (lambda: enterprise_skip(ctx, f) or skip(f"Not executed: {f}")))()

    def oidc001() -> Result:
        r = c.get("/api/v1/auth/oidc/config")
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text}")
        j = r.json()
        return ok(json.dumps(j))

    runners["OIDC-001"] = oidc001
    runners["OIDC-002"] = lambda: skip("Requires configured OIDC IdP issuer")

    def saml001() -> Result:
        r = c.get("/api/v1/auth/saml/metadata")
        content_type = r.headers.get("content-type", "").lower()
        if r.status_code != 200:
            return fail(f"SAML metadata expected 200, got {r.status_code}: {r.text[:160]}")
        if "xml" not in content_type:
            return fail(f"SAML metadata expected XML content type, got {content_type!r}")
        if "EntityDescriptor" not in r.text:
            return fail("SAML metadata XML did not contain EntityDescriptor")
        return ok("SAML metadata returned 200 application/xml EntityDescriptor")

    runners["SAML-001"] = saml001
    runners["SAML-002"] = lambda: skip("Requires SAML IdP")

    for tid, feature in [
        ("LIN-001", "lineage graph"),
        ("LIN-002", "lineage edge"),
        ("LIN-003", "experiment lineage stitch"),
        ("EXP-003", "experiment run"),
        ("EXP-004", "get experiment run"),
        ("EVL-001", "benchmark presets"),
        ("EVL-002", "create org preset"),
        ("EVL-003", "evaluation webhook"),
        ("EVL-004", "evaluation updated webhook"),
        ("EVL-005", "get evaluation run"),
        ("EVL-006", "duplicate preset slug"),
    ]:
        runners[tid] = (lambda f=feature: (lambda: enterprise_skip(ctx, f) or skip(f)))()

    # Override a few enterprise APIs that may still respond usefully
    def lin001() -> Result:
        ctx.ensure_admin()
        m = ctx.created.get("model")
        mid = m["id"] if m else "00000000-0000-0000-0000-000000000001"
        r = c.get(
            "/api/v1/lineage/graph",
            headers=ctx.admin_headers,
            params={"center_type": "model", "center_id": mid},
        )
        if r.status_code == 403:
            return skip("Lineage commercial-gated (403)")
        return expect_status(r, 200)

    runners["LIN-001"] = lin001

    def evl001() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/evaluations/benchmark-presets", headers=ctx.admin_headers)
        if r.status_code == 403:
            return skip("Evaluations commercial-gated (403)")
        return expect_status(r, 200)

    runners["EVL-001"] = evl001

    def gate001() -> Result:
        ctx.ensure_admin()
        r = c.get(
            "/api/v1/lineage/graph",
            headers=ctx.admin_headers,
            params={
                "center_type": "model",
                "center_id": "00000000-0000-0000-0000-000000000001",
            },
        )
        return expect_status(r, 403)

    runners["GATE-001"] = gate001

    def gate002() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/experiments/runs", headers=ctx.admin_headers)
        return expect_status(r, 403)

    runners["GATE-002"] = gate002

    def gate003() -> Result:
        ctx.ensure_admin()
        r = c.get("/api/v1/analytics/org-dashboard", headers=ctx.admin_headers)
        return expect_status(r, 403)

    runners["GATE-003"] = gate003

    # --- UI smoke via HTTP ---
    ui = httpx.Client(base_url=UI, timeout=20.0, follow_redirects=True)

    def ui_page(path: str, must_contain: str | None = None) -> Result:
        try:
            r = ui.get(path)
        except Exception as e:
            return fail(str(e))
        if r.status_code >= 400:
            return fail(f"HTTP {r.status_code} for {path}: {r.text[:200]}")
        if must_contain and must_contain not in r.text:
            return fail(
                f"HTTP {r.status_code} for {path}, but response omitted "
                f"required marker {must_contain!r}"
            )
        return ok(f"HTTP {r.status_code} for {path}")

    runners["UI-001"] = lambda: ui_page("/")
    runners["UI-002"] = lambda: ui_page("/search")
    runners["UI-003"] = lambda: ui_page("/")
    runners["UI-004"] = lambda: ui_page("/models")
    runners["UI-005"] = lambda: skip("Lineage panel requires authenticated browser session + enterprise")
    runners["UI-006"] = lambda: ui_page("/datasets")
    runners["UI-007"] = lambda: ui_page("/prompts")
    runners["UI-008"] = lambda: ui_page("/applications")
    runners["UI-009"] = lambda: ui_page("/tools")
    runners["UI-010"] = lambda: ui_page("/artifacts")
    runners["UI-011"] = lambda: ui_page("/modules")
    runners["UI-012"] = lambda: skip("Form validation needs browser interaction")
    runners["UI-013"] = lambda: ui_page("/help")
    runners["UI-014"] = lambda: skip("Admin keys UI needs authenticated browser")
    runners["UI-015"] = lambda: skip("Admin org UI needs authenticated browser + enterprise")
    runners["UI-016"] = lambda: skip("Audit events UI needs authenticated browser")
    runners["UI-017"] = lambda: skip("Analytics charts need authenticated browser")
    runners["UI-018"] = lambda: skip("Enterprise dashboard UI not applicable/needs auth browser")
    runners["UI-019"] = lambda: skip("Create form needs authenticated browser")
    runners["UI-020"] = lambda: skip("Presets form needs authenticated browser")
    runners["UI-021"] = lambda: skip("Explorer UX needs authenticated browser")
    runners["UI-022"] = lambda: skip("Compare UX needs authenticated browser")
    runners["UI-023"] = lambda: skip("Password change UI needs authenticated browser")
    runners["UI-024"] = lambda: skip("First-visit tour needs fresh browser profile")
    runners["UI-025"] = lambda: ui_page("/login/forgot-password")
    runners["UI-026"] = lambda: skip("Reset password page needs email token")
    runners["UI-027"] = lambda: skip("Pending approvals page needs authenticated admin browser")
    runners["UI-028"] = lambda: skip("New module wizard needs authenticated browser")

    # SDK-001..022, CLI-001, DM-001/DM-005: registered by functional_sdk_runners.

    def sec001() -> Result:
        # Clear any auth_token cookie an earlier ensure_admin() left on this
        # shared client, so this request is genuinely anonymous rather than
        # silently authenticated by the cookie jar.
        c.cookies.clear()
        r = c.get("/api/v1/models")
        return expect_status(r, 401)

    runners["SEC-001"] = sec001

    def sec002() -> Result:
        # Origin must match CORS_ORIGINS for the stack under test (AHUB_UI_URL).
        origin = os.environ.get("AHUB_UI_URL", "http://localhost:19000").rstrip("/")
        r = c.options(
            "/api/v1/models",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        acao = r.headers.get("access-control-allow-origin", "")
        if r.status_code in (200, 204) and (origin in acao or acao == "*"):
            return ok(f"CORS preflight OK ACAO={acao}")
        return fail(f"status={r.status_code} ACAO={acao} body={r.text[:200]}")

    runners["SEC-002"] = sec002

    def sec003() -> Result:
        ctx.ensure_admin()
        r = c.get(
            "/api/v1/search",
            headers=ctx.admin_headers,
            params={"q": "' OR 1=1 --", "limit": 5},
        )
        if r.status_code in (200, 400) and "Traceback" not in r.text and "psycopg" not in r.text.lower():
            return ok(f"HTTP {r.status_code}; no SQL error leak")
        return fail(f"{r.status_code} {r.text[:240]}")

    runners["SEC-003"] = sec003

    def neg001() -> Result:
        # Duplicate name: try create same model name twice
        ctx.ensure_editor()
        nm = f"dup-{ctx.suffix}"
        p = {"name": nm, "description": "dup1"}
        r1 = c.post("/api/v1/models", headers=ctx.editor_headers, json=p)
        r2 = c.post("/api/v1/models", headers=ctx.editor_headers, json=p)
        if r1.status_code not in (200, 201):
            return fail(f"seed model expected 200/201, got {r1.status_code}: {r1.text[:120]}")
        if r2.status_code != 400:
            return fail(f"duplicate model expected 400, got {r2.status_code}: {r2.text[:120]}")
        detail = str(r2.json().get("detail", ""))
        if "already exists" not in detail.lower():
            return fail(f"duplicate 400 did not explain the conflict: {detail!r}")
        return ok(f"duplicate rejected 400: {detail}")

    runners["NEG-001"] = neg001

    def neg002() -> Result:
        ctx.ensure_admin()
        empty = c.get(
            "/api/v1/search",
            headers=ctx.admin_headers,
            params={"q": "", "limit": 5},
        )
        omitted = c.get(
            "/api/v1/search",
            headers=ctx.admin_headers,
            params={"limit": 5},
        )
        if empty.status_code != 200 or omitted.status_code != 200:
            return fail(
                f"empty={empty.status_code} omitted={omitted.status_code}; "
                f"empty_body={empty.text[:120]}"
            )
        empty_items = empty.json()
        omitted_items = omitted.json()
        if not isinstance(empty_items, list) or not isinstance(omitted_items, list):
            return fail("search response was not a JSON list")
        empty_ids = [item.get("id") for item in empty_items]
        omitted_ids = [item.get("id") for item in omitted_items]
        if empty_ids != omitted_ids:
            return fail(
                "empty q did not behave as omitted q: "
                f"empty={empty_ids} omitted={omitted_ids}"
            )
        return ok(f"empty q matched omitted q at HTTP 200 ({len(empty_ids)} result(s))")

    runners["NEG-002"] = neg002

    def neg003() -> Result:
        ctx.ensure_viewer()
        r = c.get("/api/v1/audit/events", headers=ctx.viewer_headers)
        return expect_status(r, 403)

    runners["NEG-003"] = neg003

    def neg004() -> Result:
        ctx.ensure_editor()
        r = c.post(
            "/api/v1/governance/cross-tenant-grants",
            headers=ctx.editor_headers,
            json={
                "resource_type": "model",
                "resource_id": str(uuid.uuid4()),
                "grantee_organization_id": str(uuid.uuid4()),
            },
        )
        return expect_status(r, 403)

    runners["NEG-004"] = neg004

    def neg005() -> Result:
        ctx.ensure_viewer()
        r = c.post("/api/v1/embed/backfill", headers=ctx.viewer_headers, json={})
        return expect_status(r, 403)

    runners["NEG-005"] = neg005

    def doc001() -> Result:
        r = c.get("/openapi.json")
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text[:200]}")
        j = r.json()
        if str(j.get("openapi", "")).startswith("3"):
            return ok(f"openapi={j.get('openapi')} paths={len(j.get('paths', {}))}")
        return fail(str(j)[:200])

    runners["DOC-001"] = doc001

    def doc002() -> Result:
        r = c.get("/api/docs")
        content_type = r.headers.get("content-type", "").lower()
        body = r.text.lower()
        if r.status_code != 200:
            return fail(f"Swagger UI expected 200, got {r.status_code}: {r.text[:160]}")
        if "html" not in content_type:
            return fail(f"Swagger UI expected HTML content type, got {content_type!r}")
        if "<html" not in body or "swagger" not in body:
            return fail("Swagger UI response lacked HTML and Swagger markers")
        return ok("HTTP 200 text/html Swagger UI loaded")

    runners["DOC-002"] = doc002

    def perf001() -> Result:
        ctx.ensure_admin()
        import time

        times = []
        for _ in range(10):
            t0 = time.perf_counter()
            r = c.get("/api/v1/search", headers=ctx.admin_headers, params={"q": "model", "limit": 10})
            times.append((time.perf_counter() - t0) * 1000)
            if r.status_code != 200:
                return fail(f"search failed {r.status_code} {r.text[:200]}")
        times.sort()
        p95 = times[int(0.95 * (len(times) - 1))]
        return ok(f"n=10 p95={p95:.1f}ms max={max(times):.1f}ms (baseline only; no SLO asserted)")

    runners["PERF-001"] = perf001

    def perf002() -> Result:
        ctx.ensure_admin()
        import time

        t0 = time.perf_counter()
        r = c.get("/api/v1/dashboard/stats", headers=ctx.admin_headers)
        ms = (time.perf_counter() - t0) * 1000
        if r.status_code != 200:
            return fail(f"{r.status_code} {r.text[:200]}")
        return ok(f"dashboard/stats latency={ms:.1f}ms (baseline only)")

    runners["PERF-002"] = perf002

    # Phase-8 catalogue parity (CRUD/VER/ARCH/CS/DM/SEC/SDK/UI fillers).
    from functional_parity_runners import register_parity_runners

    register_parity_runners(
        runners,
        ctx,
        ok=ok,
        fail=fail,
        skip=skip,
        expect_status=expect_status,
        items=items,
        enterprise_skip=enterprise_skip,
        not_run=not_run,
        playwright_junit=os.environ.get("AHUB_PLAYWRIGHT_JUNIT"),
    )

    from functional_sdk_runners import register_sdk_cli_dm_runners

    # After parity so real SDK/CLI/DM runners replace soft-skip stubs.
    register_sdk_cli_dm_runners(
        runners,
        ctx,
        ok=ok,
        fail=fail,
        skip=skip,
        enterprise_skip=enterprise_skip,
    )

    # The public harness remains complete without the optional Commercial package.
    try:
        from aihub_commercial.functional_runners import register_enterprise_runners
    except ModuleNotFoundError as exc:
        if exc.name not in {
            "aihub_commercial",
            "aihub_commercial.functional_runners",
        }:
            raise
    else:
        register_enterprise_runners(
            runners,
            ctx,
            ok=ok,
            fail=fail,
            skip=skip,
            expect_status=expect_status,
            enterprise_skip=enterprise_skip,
        )

    from functional_ephemeral_runners import register_ephemeral_runners

    # Last: SEC ephemeral boots, DM round-trip, PLT-003/005 override stubs.
    register_ephemeral_runners(
        runners,
        ctx,
        ok=ok,
        fail=fail,
        skip=skip,
        enterprise_skip=enterprise_skip,
        expect_status=expect_status,
    )

    from functional_community_release_runners import (
        register_community_release_runners,
    )

    # Fixture-backed checks that are part of Community, not the Commercial plugin.
    register_community_release_runners(
        runners,
        ctx,
        ok=ok,
        fail=fail,
        skip=skip,
    )

    return runners


def write_results(
    results: dict[str, Result],
    edition: str,
    executed_at: str,
    runner_ids: set[str] | None = None,
) -> tuple[Path, dict[str, int], dict[str, float | int]]:
    default_out = (
        SRC.parent / f"AI_Asset_Hub_Functional_Test_Cases_{date.today().isoformat()}.xlsx"
    )
    out = Path(os.environ.get("AHUB_RESULTS_WORKBOOK_PATH", default_out))
    out.parent.mkdir(parents=True, exist_ok=True)
    wb = load_workbook(SRC)

    # Update README
    readme = wb["README"]
    readme["A10"] = f"Execution run: {executed_at}"
    readme["A11"] = f"Environment: {BASE} / {UI}"
    readme["A12"] = f"Edition under test: {edition}"
    readme["A13"] = "Result columns added: Status, Actual Result, Notes"
    readme["A14"] = (
        "Statuses: Pass | Fail | Skipped | Not Run | Blocked | Error. "
        "Skipped means a runner ran and declined for a named external dependency; "
        "Not Run means no runner exists, so the case was never exercised."
    )
    for row in range(10, 15):
        readme[f"A{row}"].font = Font(name="Calibri", size=11)

    ws = wb["Test_Cases"]
    # Ensure result columns
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    col_status = headers.index("Status") + 1 if "Status" in headers else None
    col_actual = headers.index("Actual Result") + 1 if "Actual Result" in headers else None
    col_notes = headers.index("Notes") + 1 if "Notes" in headers else None
    if col_status is None:
        col_status = ws.max_column + 1
        ws.cell(1, col_status, "Status")
    if col_actual is None:
        col_actual = ws.max_column + 1
        ws.cell(1, col_actual, "Actual Result")
    if col_notes is None:
        col_notes = ws.max_column + 1
        ws.cell(1, col_notes, "Notes")

    fill = PatternFill("solid", fgColor="0E2841")
    font = Font(color="FFFFFF", bold=True)
    for col in (col_status, col_actual, col_notes):
        cell = ws.cell(1, col)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    status_fills = {
        "Pass": PatternFill("solid", fgColor="C6EFCE"),
        "Not Applicable": PatternFill("solid", fgColor="D9EAF7"),
        "Fail": PatternFill("solid", fgColor="FFC7CE"),
        "Skipped": PatternFill("solid", fgColor="FFEB9C"),
        "Not Run": PatternFill("solid", fgColor="E8E8E8"),
        "Blocked": PatternFill("solid", fgColor="FCE4D6"),
        "Error": PatternFill("solid", fgColor="FFC7CE"),
    }

    counts = {
        "Pass": 0,
        "Not Applicable": 0,
        "Fail": 0,
        "Skipped": 0,
        "Not Run": 0,
        "Blocked": 0,
        "Error": 0,
    }
    ids_seen: Counter[str] = Counter()
    rows_with_runner = 0
    for r in range(2, ws.max_row + 1):
        tc_id = ws.cell(r, 1).value
        if tc_id:
            ids_seen[tc_id] += 1
            if runner_ids and tc_id in runner_ids:
                rows_with_runner += 1
        status, actual = results.get(tc_id, ("Not Run", "No runner executed"))
        counts[status] = counts.get(status, 0) + 1
        ws.cell(r, col_status, status)
        excel_safe_actual = ILLEGAL_CHARACTERS_RE.sub("", actual or "")
        ws.cell(r, col_actual, excel_safe_actual[:2000])
        note = ""
        edition_req = ws.cell(r, 5).value
        if status == "Skipped" and edition_req == "Enterprise" and edition != "enterprise":
            note = "Edition mismatch"
        ws.cell(r, col_notes, note)
        for col in (col_status, col_actual, col_notes):
            ws.cell(r, col).alignment = Alignment(wrap_text=True, vertical="top")
        if status in status_fills:
            ws.cell(r, col_status).fill = status_fills[status]

    ws.column_dimensions[get_column_letter(col_status)].width = 16
    ws.column_dimensions[get_column_letter(col_actual)].width = 48
    ws.column_dimensions[get_column_letter(col_notes)].width = 18

    dv = DataValidation(
        type="list",
        formula1='"Pass,Not Applicable,Fail,Skipped,Blocked,Error,Not Run"',
        allow_blank=True,
    )
    ws.add_data_validation(dv)
    dv.add(f"{get_column_letter(col_status)}2:{get_column_letter(col_status)}{ws.max_row}")

    # Summary sheet
    if "Execution_Summary" in wb.sheetnames:
        del wb["Execution_Summary"]
    summary = wb.create_sheet("Execution_Summary", 0)
    summary["A1"] = "AI Asset Hub — Functional Test Execution Summary"
    summary["A1"].font = Font(bold=True, size=14, color="0E2841")
    summary["A3"] = "Executed at"
    summary["B3"] = executed_at
    summary["A4"] = "API base"
    summary["B4"] = BASE
    summary["A5"] = "UI base"
    summary["B5"] = UI
    summary["A6"] = "Edition"
    summary["B6"] = edition
    summary["A7"] = "Admin"
    summary["B7"] = ADMIN_EMAIL
    total = sum(counts.values())
    metrics = _summary_metrics(counts, ids_seen, rows_with_runner)

    summary["A9"] = "Status"
    summary["B9"] = "Count"
    summary["A9"].font = Font(bold=True)
    summary["B9"].font = Font(bold=True)
    summary["A10"] = "Total cases"
    summary["B10"] = total
    summary["A10"].font = Font(bold=True)
    summary["B10"].font = Font(bold=True)
    row = 11
    for k in (
        "Pass",
        "Not Applicable",
        "Fail",
        "Skipped",
        "Not Run",
        "Blocked",
        "Error",
    ):
        summary[f"A{row}"] = k
        summary[f"B{row}"] = counts.get(k, 0)
        if k in status_fills:
            summary[f"A{row}"].fill = status_fills[k]
        row += 1

    row += 1
    summary[f"A{row}"] = "Pass rate (of total cases)"
    summary[f"B{row}"] = (
        f"{metrics['pass_rate_pct']:.1f} per cent "
        f"({counts.get('Pass', 0)} of {total})"
    )
    summary[f"A{row}"].font = Font(bold=True)
    row += 1
    summary[f"A{row}"] = "Executed coverage"
    summary[f"B{row}"] = (
        f"{metrics['executed_coverage_pct']:.1f} per cent "
        f"({metrics['executed_cases']} Pass or Fail cases of {total})"
    )
    summary[f"A{row}"].font = Font(bold=True)
    row += 1
    summary[f"A{row}"] = "Runner coverage"
    summary[f"B{row}"] = (
        f"{metrics['runner_coverage_pct']:.1f} per cent "
        f"({metrics['runner_cases']} of {total} cases have an automated runner)"
    )
    summary[f"A{row}"].font = Font(bold=True)
    if metrics["duplicate_ids"]:
        row += 1
        summary[f"A{row}"] = "Duplicate case IDs"
        summary[f"B{row}"] = (
            f"{metrics['duplicate_ids']} repeated rows "
            f"({metrics['unique_ids']} unique IDs across {total} rows)"
        )

    row += 2
    summary[f"A{row}"] = "Overall smoke verdict"
    non_green = sum(
        counts.get(status, 0)
        for status in ("Fail", "Skipped", "Not Run", "Blocked", "Error")
    )
    verdict = _overall_verdict(counts)
    summary[f"B{row}"] = (
        f"{verdict}: {counts.get('Pass', 0)} passed, "
        f"{counts.get('Not Applicable', 0)} were catalogue-scoped Not Applicable, "
        f"and {non_green} were failing or unexecuted."
    )
    row += 2
    summary[f"A{row}"] = "Not Applicable cases"
    not_applicable_rows = []
    for case_row in range(2, ws.max_row + 1):
        if ws.cell(case_row, col_status).value == "Not Applicable":
            not_applicable_rows.append(
                f"{ws.cell(case_row, 1).value}: Edition={ws.cell(case_row, 5).value}"
            )
    summary[f"B{row}"] = "\n".join(not_applicable_rows) if not_applicable_rows else "None"
    summary[f"B{row}"].alignment = Alignment(wrap_text=True, vertical="top")
    row += 2
    summary[f"A{row}"] = "Notes"
    summary[f"A{row + 1}"] = (
        "Automated API execution against local Docker Compose. "
        "Pass rate is measured against every case in the catalogue, not only the "
        "cases that executed. Executed coverage counts only Pass and Fail results. "
        "Skipped means a runner ran and declined for a named "
        "external dependency (identity provider, MLflow, real browser session, "
        "e-mail token, Enterprise licence). Not Applicable is derived only from the "
        "catalogue Edition column. Not Run means no runner exists yet, so the case "
        "was never exercised and proves nothing."
    )
    summary[f"A{row + 1}"].alignment = Alignment(wrap_text=True, vertical="top")
    summary.column_dimensions["A"].width = 28
    summary.column_dimensions["B"].width = 80

    wb.save(out)
    return out, counts, metrics


def _summary_metrics(
    counts: dict[str, int],
    ids_seen: Counter[str],
    rows_with_runner: int,
) -> dict[str, float | int]:
    """Pass rate against the whole catalogue, plus how much of it has a runner.

    Everything is counted per catalogue row so the numerator and denominator agree.
    ``duplicate_ids`` is reported because a repeated TC ID inflates the row total.
    """
    total = sum(counts.values())
    executed_cases = counts.get("Pass", 0) + counts.get("Fail", 0)
    return {
        "total": total,
        "unique_ids": len(ids_seen),
        "duplicate_ids": sum(n - 1 for n in ids_seen.values() if n > 1),
        "pass_rate_pct": (counts.get("Pass", 0) / total * 100) if total else 0.0,
        "executed_cases": executed_cases,
        "executed_coverage_pct": (executed_cases / total * 100) if total else 0.0,
        "runner_cases": rows_with_runner,
        "runner_coverage_pct": (rows_with_runner / total * 100) if total else 0.0,
    }


def _overall_verdict(counts: dict[str, int]) -> str:
    """Pass only when every applicable result passed and all others are explicit N/A."""
    non_green = sum(
        counts.get(status, 0)
        for status in ("Fail", "Skipped", "Not Run", "Blocked", "Error")
    )
    return "Pass" if non_green == 0 else "Fail"


def _distribution_site_dirs() -> list[str]:
    """Directories where pip may have written ``.pth`` files for this interpreter.

    The interpreter's own purelib (and platlib when it differs) cover a venv or
    a system-scheme install. The user site is included only when user-scheme
    installs are enabled, because that is where ``pip install --user`` writes.
    """
    import site
    import sysconfig

    dirs: list[str] = []
    seen: set[str] = set()

    def _add(path: str | None) -> None:
        if path and path not in seen:
            seen.add(path)
            dirs.append(path)

    _add(sysconfig.get_path("purelib"))
    _add(sysconfig.get_path("platlib"))
    if site.ENABLE_USER_SITE:
        user = site.getusersitepackages()
        if isinstance(user, (list, tuple)):
            for item in user:
                _add(item)
        else:
            _add(user)
    return dirs


def _script_dirs_for_path() -> list[str]:
    """Console-script directories pip may have written ``ahub`` into."""
    import site
    import sysconfig

    dirs: list[str] = []
    seen: set[str] = set()

    def _add(path: str | None) -> None:
        if path and path not in seen:
            seen.add(path)
            dirs.append(path)

    _add(sysconfig.get_path("scripts"))
    if site.ENABLE_USER_SITE:
        for scheme in sysconfig.get_scheme_names():
            if "user" in scheme:
                _add(sysconfig.get_path("scripts", scheme))
    return dirs


def _reread_site_after_install() -> None:
    """Re-read ``.pth`` files written by pip in this already-running interpreter.

    Do not add ``pip install -e sdk/python`` to ``.github/workflows/ci.yml`` to
    paper over a missing import. That would take the stamp-and-import early
    return, this install path would never run on a clean runner, and the defect
    would survive again. The GitHub Actions failure of 31 August 2026 was
    exactly that path: install succeeded, then ``import ai_asset_hub`` failed
    because a setuptools editable install writes ``__editable__*.pth`` and
    ``.pth`` files are processed at interpreter startup. ``importlib.invalidate_caches()``
    does not read them. ``site.addsitedir()`` does.
    """
    import site

    for directory in _distribution_site_dirs():
        if os.path.isdir(directory):
            site.addsitedir(directory)


def _ensure_sdk_installed() -> None:
    """Install the in-repo Python SDK into the harness environment.

    SDK/CLI catalogue cases are harness gaps when the package is missing — never
    Skipped. Fail loudly so a broken install surfaces as Error/exit rather than
    a soft skip.
    """
    import importlib
    import shutil
    import subprocess

    sdk_dir = ROOT / "sdk" / "python"
    marker = ROOT / ".aihub-test" / "sdk-installed.stamp"
    marker.parent.mkdir(parents=True, exist_ok=True)
    # Ensure pip's script dirs are on PATH so ``ahub`` resolves after install.
    path_parts = os.environ.get("PATH", "").split(os.pathsep)
    for scripts_dir in _script_dirs_for_path():
        if scripts_dir and scripts_dir not in path_parts:
            path_parts.insert(0, scripts_dir)
    os.environ["PATH"] = os.pathsep.join(p for p in path_parts if p)

    # Cheap repeat: if import works and stamp matches pyproject mtime, skip reinstall.
    pyproject = sdk_dir / "pyproject.toml"
    stamp_payload = f"{pyproject.stat().st_mtime_ns}\n" if pyproject.exists() else ""
    if marker.exists() and marker.read_text() == stamp_payload:
        try:
            importlib.import_module("ai_asset_hub")
            importlib.import_module("ai_asset_hub.cli")
            which = subprocess.run(
                ["ahub", "--help"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if which.returncode == 0:
                return
        except Exception:
            pass

    print(f"Installing SDK editable from {sdk_dir} …")
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-e", str(sdk_dir), "-q"],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode != 0:
        raise SystemExit(
            "FATAL: pip install -e sdk/python failed — SDK/CLI cases cannot run.\n"
            f"stdout: {proc.stdout[-500:]}\nstderr: {proc.stderr[-800:]}"
        )
    try:
        _reread_site_after_install()
        importlib.invalidate_caches()
        importlib.import_module("ai_asset_hub")
        from ai_asset_hub import Client  # noqa: F401
    except Exception as exc:
        raise SystemExit(f"FATAL: SDK installed but not importable: {exc}") from exc

    # Confirm console script is on PATH for CLI cases.
    which = subprocess.run(
        ["ahub", "--help"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if which.returncode != 0:
        resolved = shutil.which("ahub")
        raise SystemExit(
            "FATAL: `ahub` console script not runnable after install "
            f"(rc={which.returncode}): {which.stderr[:400] or which.stdout[:400]}\n"
            f"scripts_dirs={_script_dirs_for_path()} which={resolved} "
            f"PATH={os.environ.get('PATH', '')[:300]}"
        )
    marker.write_text(stamp_payload)
    print("SDK install OK (ai_asset_hub + ahub)")


def _clear_rate_limit_buckets() -> None:
    """Clear rate-limit keys only in the explicitly named test Compose project."""
    import subprocess

    project = os.environ.get("AHUB_DOCKER_PROJECT")
    if not project:
        return
    compose_file = (
        ROOT / "docker-compose.test.yml"
        if project == "aihub-test"
        else ROOT / "docker-compose.yml"
    )
    compose = [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        str(compose_file),
        "exec",
        "-T",
        "redis",
        "redis-cli",
    ]
    try:
        keys = subprocess.run(
            [*compose, "KEYS", "rl:*"],
            cwd=str(ROOT),
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        for key in (keys.stdout or "").splitlines():
            key = key.strip()
            if key:
                subprocess.run(
                    [*compose, "DEL", key],
                    cwd=str(ROOT),
                    check=False,
                    capture_output=True,
                    timeout=5,
                )
    except (OSError, subprocess.SubprocessError):
        return


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Execute AI Asset Hub functional test cases against a live stack.",
    )
    parser.add_argument(
        "--phase",
        metavar="N",
        type=int,
        default=None,
        help="Run only cases whose TC_ID starts with the given phase prefix (e.g. --phase 1 runs PLT-*, AUTH-*, KEY-*).",
    )
    try:
        commercial_runners_available = (
            importlib.util.find_spec("aihub_commercial.functional_runners") is not None
        )
    except ModuleNotFoundError:
        commercial_runners_available = False
    edition_choices = (
        ("community", "enterprise", "both")
        if commercial_runners_available
        else ("community",)
    )
    parser.add_argument(
        "--edition",
        choices=edition_choices,
        default="community",
        help=(
            "Execute Community, Enterprise, or both catalogues."
            if commercial_runners_available
            else "Execute the Community catalogue."
        ),
    )
    parser.add_argument(
        "--junit-xml",
        metavar="PATH",
        dest="junit_xml",
        default=None,
        help="Write a JUnit-compatible XML report to PATH (for CI result upload).",
    )
    parser.add_argument(
        "--pass-label",
        metavar="NAME",
        default=None,
        help="Optional label recorded in Actual Result.",
    )
    parser.add_argument(
        "--write-results-json",
        metavar="PATH",
        default=None,
        help="Write raw {tc_id: [status, actual]} JSON for release assertion.",
    )
    if commercial_runners_available:
        parser.add_argument(
            "--merge-from",
            nargs=2,
            metavar=("COMMUNITY_JSON", "ENTERPRISE_JSON"),
            default=None,
            help="Merge two pass JSON files and write the release workbook.",
        )
    else:
        parser.set_defaults(merge_from=None)
    parser.add_argument(
        "--playwright-junit",
        metavar="PATH",
        default=None,
        help=(
            "Playwright junit.xml used to resolve Automation=P UI cases. "
            "Also accepted via AHUB_PLAYWRIGHT_JUNIT. If absent, every P UI case is Not Run."
        ),
    )
    parser.add_argument(
        "--shuffle-seed",
        metavar="N",
        type=int,
        default=None,
        help="Shuffle case execution order with this seed (order-independence self-check).",
    )
    return parser.parse_args()


# Phase-prefix mapping: phase number -> list of TC_ID area prefixes included in that phase
_PHASE_PREFIXES: dict[int, list[str]] = {
    1: ["PLT-", "AUTH-", "KEY-"],
    2: ["MOD-", "DST-", "PRM-", "APP-", "TOOL-", "ART-"],
    3: ["SRCH-", "SEM-", "SAV-", "ANAL-", "DISC-", "MODHUB-"],
    4: ["RBAC-", "AUDIT-", "UI-"],
    5: ["SDK-", "CLI-", "INT-"],
    6: ["SEC-", "DM-", "CS-", "CRUD-", "VER-", "ARCH-"],
}


def _tc_id_matches_phase(tc_id: str, phase: int) -> bool:
    prefixes = _PHASE_PREFIXES.get(phase)
    if prefixes is None:
        return True
    return any(tc_id.startswith(p) for p in prefixes)


def _load_case_editions() -> dict[str, str]:
    wb = load_workbook(SRC, read_only=True)
    ws = wb["Test_Cases"]
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    edition_col = headers.index("Edition") + 1 if "Edition" in headers else 5
    out: dict[str, str] = {}
    for r in range(2, ws.max_row + 1):
        tc_id = ws.cell(r, 1).value
        if not tc_id:
            continue
        out[str(tc_id)] = str(ws.cell(r, edition_col).value or "Both")
    wb.close()
    return out


def _load_case_automation() -> dict[str, str]:
    """Return TC_ID → Automation letter (Y/P/N/…)."""
    wb = load_workbook(SRC, read_only=True)
    ws = wb["Test_Cases"]
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    auto_col = headers.index("Automation") + 1 if "Automation" in headers else None
    out: dict[str, str] = {}
    if auto_col is None:
        wb.close()
        return out
    for r in range(2, ws.max_row + 1):
        tc_id = ws.cell(r, 1).value
        if not tc_id:
            continue
        out[str(tc_id)] = str(ws.cell(r, auto_col).value or "").strip().upper()
    wb.close()
    return out


def _case_matches_pass(case_edition: str, pass_edition: str) -> bool:
    ce = (case_edition or "Both").strip().lower()
    if pass_edition == "community":
        return ce in ("both", "community")
    if pass_edition == "enterprise":
        return ce in ("both", "enterprise")
    return True


def _edition_exclusion_result(
    tc_id: str,
    case_edition: str,
    pass_edition: str,
    automation: str,
) -> Result:
    """Record edition exclusion without discarding Playwright ownership evidence."""
    detail = (
        f"catalogue Edition={case_edition} excludes "
        f"the {pass_edition} pass"
    )
    if automation == "P":
        from ui_playwright_claims import claim_trace

        detail = f"{detail}; Playwright evidence: {claim_trace(tc_id)}"
    return not_applicable(detail)


def _annotate_pass(result: Result, pass_label: str) -> Result:
    status, actual = result
    prefix = f"[pass={pass_label}] "
    if actual.startswith("[pass="):
        return status, actual
    return status, f"{prefix}{actual}"


def _merge_edition_results(
    community: dict[str, Result],
    enterprise: dict[str, Result],
    case_editions: dict[str, str],
) -> dict[str, Result]:
    """Preserve the most severe status observed across edition passes."""
    severity = {
        "Not Applicable": -1,
        "Pass": 0,
        "Skipped": 1,
        "Not Run": 2,
        "Blocked": 3,
        "Fail": 4,
        "Error": 5,
    }

    def body(actual: str) -> str:
        return actual.split("] ", 1)[-1] if actual.startswith("[pass=") else actual

    merged: dict[str, Result] = {}
    for tc_id in set(community) | set(enterprise):
        if tc_id in enterprise and tc_id in community:
            st_e, act_e = enterprise[tc_id]
            st_c, act_c = community[tc_id]
            case_edition = case_editions.get(tc_id, "Both")
            if st_c == st_e == "Not Applicable":
                raise ValueError(
                    f"{tc_id}: Not Applicable in both editions is forbidden "
                    f"(catalogue Edition={case_edition})"
                )
            if st_c == "Not Applicable" and _case_matches_pass(
                case_edition, "community"
            ):
                raise ValueError(
                    f"{tc_id}: Community cannot be Not Applicable when "
                    f"catalogue Edition={case_edition}"
                )
            if st_e == "Not Applicable" and _case_matches_pass(
                case_edition, "enterprise"
            ):
                raise ValueError(
                    f"{tc_id}: Enterprise cannot be Not Applicable when "
                    f"catalogue Edition={case_edition}"
                )
            if severity.get(st_c, severity["Error"]) > severity.get(
                st_e, severity["Error"]
            ):
                selected_pass, selected_status, selected_actual = (
                    "community",
                    st_c,
                    act_c,
                )
                other_pass, other_status, other_actual = "enterprise", st_e, act_e
            else:
                selected_pass, selected_status, selected_actual = (
                    "enterprise",
                    st_e,
                    act_e,
                )
                other_pass, other_status, other_actual = "community", st_c, act_c
            merged[tc_id] = (
                selected_status,
                f"[merge: {selected_pass}={selected_status}, "
                f"{other_pass}={other_status}; preserved {selected_pass}] "
                f"{selected_pass}: {body(selected_actual)} | "
                f"{other_pass}: {body(other_actual)}",
            )
        elif tc_id in enterprise:
            if enterprise[tc_id][0] == "Not Applicable":
                raise ValueError(
                    f"{tc_id}: Enterprise-only result cannot be Not Applicable "
                    "without a Community counterpart"
                )
            merged[tc_id] = _annotate_pass(enterprise[tc_id], "enterprise")
        else:
            if community[tc_id][0] == "Not Applicable":
                raise ValueError(
                    f"{tc_id}: Community-only result cannot be Not Applicable "
                    "without an Enterprise counterpart"
                )
            merged[tc_id] = _annotate_pass(community[tc_id], "community")
    return merged


_EDITION_SKIP_MARKERS = (
    "Requires Enterprise edition",
    "Enterprise feature gated (403) on community",
    "commercial-gated (403)",
    "gated on commercial edition",
)


def _assert_no_edition_skips(results: dict[str, Result]) -> list[str]:
    offenders: list[str] = []
    for tc_id, (status, actual) in results.items():
        if status != "Skipped":
            continue
        if any(m in (actual or "") for m in _EDITION_SKIP_MARKERS):
            offenders.append(f"{tc_id}: {actual[:160]}")
    return offenders


def _write_junit_xml(results: dict[str, Result], path: str, suite_name: str = "FunctionalTests") -> None:
    """Write a minimal JUnit XML file compatible with GitHub Actions / Azure DevOps."""
    failure_statuses = ("Fail", "Error", "Skipped", "Not Run", "Blocked")
    skipped_statuses = ("Not Applicable",)
    total = len(results)
    failures = sum(1 for s, _ in results.values() if s in failure_statuses)
    skipped = sum(1 for s, _ in results.values() if s in skipped_statuses)

    suite = ET.Element(
        "testsuite",
        name=suite_name,
        tests=str(total),
        failures=str(failures),
        skipped=str(skipped),
        errors="0",
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    for tc_id, (status, notes) in results.items():
        case = ET.SubElement(suite, "testcase", classname="functional", name=tc_id)
        if status in failure_statuses:
            fail_el = ET.SubElement(case, "failure", message=notes[:200])
            fail_el.text = notes
        elif status in skipped_statuses:
            skip_el = ET.SubElement(
                case, "skipped", message=f"{status}: {notes[:200]}"
            )
            skip_el.text = notes

    tree = ET.ElementTree(suite)
    ET.indent(tree, space="  ")
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(str(out_path), encoding="unicode", xml_declaration=True)
    print(f"JUnit XML written to {out_path}")


def _run_pass(
    *,
    pass_edition: str,
    phase_filter: int | None,
    pass_label: str,
    case_editions: dict[str, str],
    junit_xml: str | None,
    shuffle_seed: int | None = None,
) -> dict[str, Result]:
    _ensure_sdk_installed()
    _clear_rate_limit_buckets()
    ctx = Ctx()
    try:
        er = ctx.client.get("/api/v1/edition")
        if er.status_code == 200:
            ctx.edition = er.json().get("edition", "unknown")
    except Exception as e:
        raise SystemExit(f"API not reachable at {BASE}: {e}")

    print(
        f"\n=== Pass: {pass_label} (filter={pass_edition}, live_edition={ctx.edition}) ==="
    )
    if pass_edition == "enterprise" and ctx.edition != "enterprise":
        print(
            f"WARNING: pass filter is enterprise but live API reports edition={ctx.edition}"
        )
    if pass_edition == "community" and ctx.edition == "enterprise":
        print(
            "NOTE: live API is enterprise while filtering community/Both cases; "
            "enterprise_skip() will not fire. Prefer a community stack for this pass."
        )

    runners = build_runners(ctx)
    automation = _load_case_automation()
    results: dict[str, Result] = {}
    wb = load_workbook(SRC, read_only=True)
    ws = wb["Test_Cases"]
    tc_ids = [ws.cell(r, 1).value for r in range(2, ws.max_row + 1)]
    wb.close()

    ordered: list[str] = []
    for tc_id in tc_ids:
        if tc_id is None:
            continue
        tc_id = str(tc_id)
        if phase_filter is not None and not _tc_id_matches_phase(tc_id, phase_filter):
            continue
        case_edition = case_editions.get(tc_id, "Both")
        if not _case_matches_pass(case_edition, pass_edition):
            results[tc_id] = _annotate_pass(
                _edition_exclusion_result(
                    tc_id,
                    case_edition,
                    pass_edition,
                    automation.get(tc_id, ""),
                ),
                pass_label,
            )
            continue
        ordered.append(tc_id)

    if shuffle_seed is not None:
        import random

        rng = random.Random(shuffle_seed)
        rng.shuffle(ordered)
        print(f"Shuffled {len(ordered)} cases with seed={shuffle_seed}")

    executed = 0
    for tc_id in ordered:
        fn = runners.get(tc_id)
        if not fn:
            auto = automation.get(tc_id, "")
            if auto in ("Y", "P"):
                # Automation=Y/P promises a real runner or Playwright claim.
                # Leaving these as Not Run hid dropped coverage (U4 title renames).
                msg = (
                    f"unresolvable claim: Automation={auto} but no automated runner "
                    f"for {tc_id}"
                )
                results[tc_id] = fail(msg)
                print(f"{tc_id}: Fail — {msg}")
            else:
                results[tc_id] = not_run("No automated runner implemented for this case")
                print(f"{tc_id}: Not Run (no runner)")
            continue
        if executed and executed % 40 == 0:
            _clear_rate_limit_buckets()
        try:
            status, actual = fn()
            results[tc_id] = _annotate_pass((status, actual), pass_label)
            print(f"{tc_id}: {status} — {actual[:120]}")
        except Exception as e:
            results[tc_id] = _annotate_pass(
                ("Error", f"{e}\n{traceback.format_exc()[-400:]}"),
                pass_label,
            )
            print(f"{tc_id}: Error — {e}")
        executed += 1

    if junit_xml:
        _write_junit_xml(results, junit_xml, suite_name=f"FunctionalTests-{pass_label}")

    ctx.client.close()
    return results


def _print_summary(
    counts: dict[str, int],
    metrics: dict[str, float | int],
    out: Path,
    results: dict[str, Result],
    case_editions: dict[str, str],
) -> None:
    print("\n=== Summary ===")
    print(f"Total cases: {metrics['total']}")
    for k in (
        "Pass",
        "Not Applicable",
        "Fail",
        "Skipped",
        "Not Run",
        "Blocked",
        "Error",
    ):
        print(f"{k}: {counts.get(k, 0)}")
    not_applicable_cases = sorted(
        tc_id for tc_id, (status, _) in results.items() if status == "Not Applicable"
    )
    for tc_id in not_applicable_cases:
        print(f"  Not Applicable: {tc_id} (catalogue Edition={case_editions.get(tc_id, 'Both')})")
    print(
        f"Pass rate (of total cases): {metrics['pass_rate_pct']:.1f}% "
        f"({counts.get('Pass', 0)} of {metrics['total']})"
    )
    print(
        f"Executed coverage: {metrics['executed_coverage_pct']:.1f}% "
        f"({metrics['executed_cases']} Pass or Fail cases of {metrics['total']})"
    )
    print(
        f"Runner coverage: {metrics['runner_coverage_pct']:.1f}% "
        f"({metrics['runner_cases']} of {metrics['total']} cases have an automated runner)"
    )
    if metrics["duplicate_ids"]:
        print(
            f"Duplicate case IDs: {metrics['duplicate_ids']} repeated rows "
            f"({metrics['unique_ids']} unique IDs across {metrics['total']} rows)"
        )
    print(f"Wrote {out}")


def _results_to_jsonable(results: dict[str, Result]) -> dict[str, list[str]]:
    return {k: [v[0], v[1]] for k, v in results.items()}


def _results_from_jsonable(data: dict[str, list[str]]) -> dict[str, Result]:
    return {k: (v[0], v[1]) for k, v in data.items()}


def main() -> None:
    args = _parse_args()

    if not SRC.exists():
        raise SystemExit(f"Missing source workbook: {SRC}")

    if args.playwright_junit:
        os.environ["AHUB_PLAYWRIGHT_JUNIT"] = args.playwright_junit

    case_editions = _load_case_editions()
    phase_filter = args.phase
    if phase_filter is not None:
        print(f"Phase filter active: running only phase {phase_filter} cases.")

    shuffle_seed = args.shuffle_seed

    if args.merge_from:
        community_path, enterprise_path = args.merge_from
        community = _results_from_jsonable(json.loads(Path(community_path).read_text()))
        enterprise = _results_from_jsonable(json.loads(Path(enterprise_path).read_text()))
        results = _merge_edition_results(community, enterprise, case_editions)
        offenders = _assert_no_edition_skips(results)
        if offenders:
            print("\nERROR: residual Enterprise-edition skips after merge:")
            for line in offenders:
                print(f"  - {line}")
            raise SystemExit(2)
        edition_label = "both (merged; most severe status preserved)"
        if args.junit_xml:
            _write_junit_xml(results, args.junit_xml, suite_name="FunctionalTests-merged")
    elif args.edition == "both":
        community = _run_pass(
            pass_edition="community",
            phase_filter=phase_filter,
            pass_label=args.pass_label or "community",
            case_editions=case_editions,
            junit_xml=(
                args.junit_xml.replace(".xml", "-community.xml")
                if args.junit_xml
                else None
            ),
            shuffle_seed=shuffle_seed,
        )
        enterprise = _run_pass(
            pass_edition="enterprise",
            phase_filter=phase_filter,
            pass_label="enterprise",
            case_editions=case_editions,
            junit_xml=(
                args.junit_xml.replace(".xml", "-enterprise.xml")
                if args.junit_xml
                else None
            ),
            shuffle_seed=shuffle_seed,
        )
        results = _merge_edition_results(community, enterprise, case_editions)
        offenders = _assert_no_edition_skips(results)
        if offenders:
            print("\nERROR: residual Enterprise-edition skips after --edition both:")
            for line in offenders:
                print(f"  - {line}")
            raise SystemExit(2)
        edition_label = "both (merged; most severe status preserved)"
        if args.junit_xml:
            _write_junit_xml(results, args.junit_xml, suite_name="FunctionalTests-merged")
    else:
        results = _run_pass(
            pass_edition=args.edition,
            phase_filter=phase_filter,
            pass_label=args.pass_label or args.edition,
            case_editions=case_editions,
            junit_xml=args.junit_xml,
            shuffle_seed=shuffle_seed,
        )
        edition_label = args.edition
        if args.write_results_json:
            Path(args.write_results_json).write_text(
                json.dumps(_results_to_jsonable(results), indent=2)
            )
            print(f"Wrote results JSON {args.write_results_json}")

    if args.write_results_json and args.merge_from:
        Path(args.write_results_json).write_text(
            json.dumps(_results_to_jsonable(results), indent=2)
        )

    executed_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    live_edition = edition_label
    try:
        with httpx.Client(base_url=BASE, timeout=10.0) as probe:
            er = probe.get("/api/v1/edition")
            if er.status_code == 200:
                live_edition = f"{edition_label} (live={er.json().get('edition')})"
    except Exception:
        pass

    out, counts, metrics = write_results(
        results, live_edition, executed_at, runner_ids=set(results)
    )
    _print_summary(counts, metrics, out, results, case_editions)
    bad_statuses = ("Fail", "Skipped", "Not Run", "Blocked", "Error")
    bad_count = sum(counts.get(status, 0) for status in bad_statuses)
    if bad_count:
        raise SystemExit(
            f"Functional harness failed: {bad_count} result(s) were "
            f"{', '.join(bad_statuses)}"
        )


if __name__ == "__main__":
    main()
