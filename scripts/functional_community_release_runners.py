"""Community release runners that need local MailHog or webhook fixtures."""

from __future__ import annotations

import json
import os
import quopri
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote

import httpx

Result = tuple[str, str]
MAILHOG_URL = os.environ.get("AHUB_MAILHOG_URL", "http://localhost:18025").rstrip("/")
WEBHOOK_URL = os.environ.get("AHUB_WEBHOOK_URL", "http://localhost:18080").rstrip("/")


def _extract_reset_token(msg: dict, *, preferred: str | None = None) -> str | None:
    bodies: list[str] = []
    content = msg.get("Content") or {}
    if isinstance(content.get("Body"), str):
        bodies.append(content["Body"])
    for part in (content.get("MIME") or {}).get("Parts") or []:
        if isinstance(part, dict) and isinstance(part.get("Body"), str):
            bodies.append(part["Body"])
    bodies.append(json.dumps(msg))

    decoded: list[str] = []
    for raw in bodies:
        candidates = [raw, unquote(raw)]
        try:
            quoted = quopri.decodestring(raw.encode()).decode("utf-8", "ignore")
            candidates.extend((quoted, unquote(quoted)))
        except Exception:
            pass
        decoded.extend(
            candidate.replace("=\r\n", "").replace("=\n", "")
            for candidate in candidates
        )

    if preferred and any(preferred in blob for blob in decoded):
        return preferred
    pattern = re.compile(
        r"(?:reset-password\?token=|[?&]token=)([A-Za-z0-9_\-]{16,})",
        re.IGNORECASE,
    )
    for blob in decoded:
        match = pattern.search(blob)
        if match:
            token = match.group(1)
            return token[2:] if token.startswith("3D") and len(token) > 18 else token
    return None


def register_community_release_runners(
    runners: dict[str, Callable[[], Result]],
    ctx: Any,
    *,
    ok: Callable[[str], Result],
    fail: Callable[[str], Result],
    skip: Callable[[str], Result],
) -> None:
    """Replace fixture-dependent stubs with executable Community checks."""
    client = ctx.client

    def auth008() -> Result:
        ctx.ensure_admin()
        email = f"reset_{ctx.suffix}@example.com"
        original_password = "ResetPass123!"
        changed_password = "ResetPass456!"
        registered = client.post(
            "/api/v1/auth/register",
            headers=ctx.admin_headers,
            json={
                "email": email,
                "password": original_password,
                "role": "viewer",
                "full_name": "Reset User",
            },
        )
        if registered.status_code not in (200, 201):
            return fail(f"register {registered.status_code} {registered.text[:160]}")
        try:
            httpx.delete(f"{MAILHOG_URL}/api/v1/messages", timeout=5.0)
        except Exception as exc:
            return skip(f"MailHog is not reachable at {MAILHOG_URL}: {exc}")
        forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
        if forgot.status_code != 200:
            return fail(f"forgot-password {forgot.status_code} {forgot.text[:160]}")
        reset_url = (forgot.json() or {}).get("reset_url") or ""
        preferred = reset_url.split("token=", 1)[1].split("&", 1)[0] if "token=" in reset_url else None
        token = None
        deadline = time.time() + 25
        while time.time() < deadline and not token:
            inbox = httpx.get(f"{MAILHOG_URL}/api/v2/messages", timeout=5.0)
            if inbox.status_code == 200:
                for message in inbox.json().get("items") or []:
                    token = _extract_reset_token(message, preferred=preferred)
                    if token:
                        break
            time.sleep(1)
        if not token:
            return fail(f"reset token never arrived at {MAILHOG_URL}")
        reset = client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": changed_password},
        )
        if reset.status_code != 200:
            return fail(f"reset {reset.status_code} {reset.text[:160]}")
        login = client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": changed_password},
        )
        if login.status_code != 200:
            return fail(f"login after reset failed {login.status_code}")
        return ok("MailHog token, reset and changed-password login succeeded")

    def modu011() -> Result:
        ctx.ensure_admin()
        try:
            before = httpx.get(f"{WEBHOOK_URL}/", timeout=5.0).text
        except Exception as exc:
            return fail(f"webhook receiver is not reachable at {WEBHOOK_URL}: {exc}")
        module = client.post(
            "/api/v1/modules",
            headers=ctx.admin_headers,
            json={"name": f"mod-hook-{ctx.suffix}", "tags": ["webhook"]},
        )
        if module.status_code not in (200, 201):
            return fail(f"create module {module.status_code} {module.text[:120]}")
        module_id = module.json()["id"]
        version = client.post(
            f"/api/v1/modules/{module_id}/versions",
            headers=ctx.admin_headers,
            json={"version": "1.0.0"},
        )
        if version.status_code not in (200, 201):
            return fail(f"version {version.status_code} {version.text[:120]}")
        version_id = version.json()["id"]
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as temporary:
            temporary.write(b"PK\x05\x06" + b"\x00" * 18)
            package_path = Path(temporary.name)
        try:
            with package_path.open("rb") as package:
                uploaded = client.post(
                    f"/api/v1/modules/{module_id}/versions/{version_id}/upload",
                    headers=ctx.admin_headers,
                    files={"file": ("pkg.zip", package, "application/zip")},
                )
            if uploaded.status_code not in (200, 201):
                return fail(f"package upload {uploaded.status_code} {uploaded.text[:160]}")
            approved = client.post(
                f"/api/v1/modules/{module_id}/versions/{version_id}/approve",
                headers=ctx.admin_headers,
                json={},
            )
            if approved.status_code not in (200, 201, 204):
                return fail(f"approve {approved.status_code} {approved.text[:160]}")
        finally:
            package_path.unlink(missing_ok=True)

        deadline = time.time() + 15
        while time.time() < deadline:
            after = httpx.get(f"{WEBHOOK_URL}/", timeout=5.0).text
            if "module_version.approved" in after or module_id in after:
                if "sha256=" in after or "SIG=" in after:
                    return ok("signed MODULE_WEBHOOK_URL POST received")
                return fail("MODULE_WEBHOOK_URL POST was received without a signature")
            time.sleep(0.5)
        return fail(
            "webhook receiver saw no module_version.approved event; "
            f"before_len={len(before)}"
        )

    runners["AUTH-008"] = auth008
    runners["MODU-011"] = modu011
