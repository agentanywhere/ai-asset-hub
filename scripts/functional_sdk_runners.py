"""Real SDK / CLI / DM runners for the functional catalogue harness.

Replaces the previous soft-skip stubs. The harness bootstrap
(``_ensure_sdk_installed``) must have already installed ``ai-asset-hub``
editable; these runners Fail loudly when the package is still missing.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import httpx

Result = tuple[str, str]
ROOT = Path(__file__).resolve().parent.parent


def register_sdk_cli_dm_runners(
    runners: dict[str, Callable[[], Result]],
    ctx: Any,
    *,
    ok: Callable[[str], Result],
    fail: Callable[[str], Result],
    skip: Callable[[str], Result],
    enterprise_skip: Callable[..., Result | None],
) -> None:
    """Register SDK-001..022, CLI-001, and DM-001/DM-005 real runners."""
    c: httpx.Client = ctx.client

    def _require_client():
        try:
            from ai_asset_hub import AuthError, Client  # type: ignore
        except Exception as exc:
            raise RuntimeError(
                f"SDK not importable after harness bootstrap: {exc}. "
                "pip install -e sdk/python must succeed before runners execute."
            ) from exc
        return Client, AuthError

    def _compose_redis(*args: str) -> subprocess.CompletedProcess:
        project = os.environ.get("AHUB_DOCKER_PROJECT", "aihub-test")
        compose_file = ROOT / "docker-compose.test.yml"
        if not compose_file.exists():
            compose_file = ROOT / "docker-compose.yml"
        return subprocess.run(
            [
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
                *args,
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )

    def _clear_rate_limits() -> None:
        """Clear Phase 0 rl:* buckets in the test-stack Redis."""
        try:
            keys = _compose_redis("KEYS", "rl:*")
            for key in (keys.stdout or "").splitlines():
                key = key.strip()
                if key:
                    _compose_redis("DEL", key)
        except (OSError, subprocess.SubprocessError):
            pass

    def _mint_key() -> str:
        cached = getattr(ctx, "_sdk_api_key", None)
        if cached:
            return cached
        ctx.ensure_admin()
        last_err = ""
        for attempt in range(3):
            _clear_rate_limits()
            kr = c.post(
                "/api/v1/auth/api-keys",
                headers=ctx.admin_headers,
                json={"name": f"sdk-{ctx.suffix}-{uuid.uuid4().hex[:4]}"},
            )
            if kr.status_code in (200, 201):
                key = (
                    kr.json().get("key")
                    or kr.json().get("api_key")
                    or kr.json().get("plaintext")
                    or kr.json().get("secret")
                )
                if not key:
                    raise RuntimeError(f"no plaintext key in response: {kr.json()}")
                ctx.api_key = key
                ctx.api_key_id = kr.json().get("id")
                ctx._sdk_api_key = key
                return key
            last_err = f"{kr.status_code} {kr.text[:160]}"
            if kr.status_code == 429:
                time.sleep(0.5)
                continue
            break
        raise RuntimeError(f"mint API key failed: {last_err}")

    def _client(**kwargs: Any):
        Client, _ = _require_client()
        key = kwargs.pop("api_key", None) or _mint_key()
        return Client(
            base_url=str(c.base_url).rstrip("/"),
            api_key=key,
            **kwargs,
        )

    def _ahub_cmd(
        *args: str,
        api_key: str | None = None,
        output: str = "json",
    ) -> subprocess.CompletedProcess:
        key = api_key or ctx.api_key or _mint_key()
        env = os.environ.copy()
        env["AHUB_BASE_URL"] = str(c.base_url).rstrip("/")
        env["AHUB_API_KEY"] = key
        ahub = shutil.which("ahub")
        if not ahub:
            raise RuntimeError(
                "`ahub` not on PATH after pip install -e sdk/python; "
                f"PATH={env.get('PATH', '')[:200]}"
            )
        # --output is a global flag and must precede the resource subcommand.
        return subprocess.run(
            [ahub, "--output", output, *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )

    # ------------------------------------------------------------------ SDK
    def sdk001() -> Result:
        try:
            client = _client()
            res = client.search(q="model", limit=5)
            if not isinstance(res, list):
                return fail(f"search returned {type(res).__name__}, expected list")
            return ok(f"search returned {len(res)} hits")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk002() -> Result:
        try:
            client = _client()
            page = client.list_models(limit=1)
            if not isinstance(page, dict):
                return fail(f"list_models returned {type(page)}")
            return ok("Client authenticated with API key")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk003() -> Result:
        Client, _ = _require_client()
        try:
            client = Client(base_url="http://127.0.0.1:1", api_key="x", max_retries=0)
            client.list_models(limit=1)
            return fail("expected connection error on invalid base URL")
        except Exception:
            return ok("raises on invalid base URL")

    def _sdk_list(attr: str) -> Result:
        try:
            client = _client()
            page = getattr(client, attr)(limit=5)
            return ok(
                f"{attr} -> {type(page).__name__} "
                f"keys={list(page)[:6] if isinstance(page, dict) else 'n/a'}"
            )
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk005() -> Result:
        try:
            client = _client()
            created = client.create_model(name=f"sdk-get-{ctx.suffix}", tags=["sdk"])
            mid = created["id"]
            got = client.get_model(mid)
            if got.get("id") != mid:
                return fail(f"get mismatch {got.get('id')} != {mid}")
            return ok(f"get_model id={mid}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk006() -> Result:
        try:
            client = _client()
            created = client.create_model(
                name=f"sdk-create-{ctx.suffix}",
                description="sdk create",
                tags=["sdk"],
            )
            mid = created["id"]
            ver = client.create_model_version(mid, version="0.1.0", changelog="sdk")
            if not ver.get("id"):
                return fail(f"version create missing id: {ver}")
            ctx.created["sdk_model"] = created
            ctx.created["sdk_model_version"] = ver
            return ok(f"model={mid} version={ver['id']}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk007() -> Result:
        try:
            client = _client()
            created = client.create_model(name=f"sdk-upd-{ctx.suffix}", tags=["sdk"])
            mid = created["id"]
            new_name = f"sdk-upd-{ctx.suffix}-renamed"
            patched = client.update_model(mid, name=new_name)
            if patched.get("name") != new_name:
                return fail(f"name not patched: {patched.get('name')}")
            return ok(f"updated name={new_name}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk008() -> Result:
        try:
            client = _client()
            created = client.create_model(name=f"sdk-arch-{ctx.suffix}", tags=["sdk"])
            mid = created["id"]
            client.archive_model(mid, reason="sdk harness")
            restored = client.restore_model(mid)
            if restored.get("archived_at") not in (None, ""):
                return fail(f"restore left archived_at={restored.get('archived_at')}")
            return ok(f"archive+restore id={mid}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk010() -> Result:
        try:
            client = _client()
            created = client.create_dataset(name=f"sdk-ds-{ctx.suffix}", tags=["sdk"])
            if not created.get("id"):
                return fail(str(created)[:200])
            return ok(f"dataset={created['id']}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk012() -> Result:
        try:
            client = _client()
            created = client.create_prompt(name=f"sdk-pr-{ctx.suffix}", tags=["sdk"])
            if not created.get("id"):
                return fail(str(created)[:200])
            return ok(f"prompt={created['id']}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk013() -> Result:
        try:
            client = _client()
            name = f"sdk-srch-{ctx.suffix}"
            created = client.create_model(name=name, tags=["sdk-search"])
            hits = client.search(q=name, limit=10)
            if not isinstance(hits, list):
                return fail(f"expected list, got {type(hits)}")
            if not hits:
                return fail("search returned an empty list after creating a matching model")
            if not any(hit.get("id") == created.get("id") for hit in hits):
                return fail(
                    f"created model {created.get('id')} absent from search hits: {hits[:3]}"
                )
            return ok(f"{len(hits)} search hits")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk014() -> Result:
        try:
            client = _client()
            hits = client.search(q="fraud", semantic=True, limit=5)
            if not isinstance(hits, list):
                return fail(f"expected list, got {type(hits)}")
            return ok(f"semantic search returned {len(hits)} hits")
        except Exception as exc:
            # Semantic may 501/503 when embeddings unavailable — Fail honestly.
            return fail(str(exc)[:240])

    def sdk015() -> Result:
        try:
            client = _client()
            created = client.create_saved_search(
                name=f"sdk-ss-{ctx.suffix}",
                params={"q": "fraud", "asset_type": "model"},
            )
            sid = created.get("id")
            if not sid:
                return fail(f"create_saved_search returned no id: {created}")
            listed = client.get_saved_searches()
            if not isinstance(listed, list):
                return fail(f"list type {type(listed)}")
            if not any(item.get("id") == sid for item in listed):
                return fail(f"saved search {sid} absent from list: {listed[:3]}")
            client.delete_saved_search(sid)
            return ok(f"saved_search id={sid}; list={len(listed)}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk017() -> Result:
        try:
            client = _client()
            art = client.create_artifact(name=f"sdk-art-{ctx.suffix}", tags=["sdk"])
            aid = art["id"]
            ver = client.create_artifact_version(aid, version="1.0.0")
            vid = ver["id"]
            with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tmp:
                tmp.write(b"sdk-upload-bytes-" + ctx.suffix.encode())
                path = tmp.name
            try:
                uploaded = client.upload_artifact_content(aid, vid, path)
                verified = client.verify_artifact_content(aid, vid)
            finally:
                Path(path).unlink(missing_ok=True)
            return ok(
                f"upload kind={uploaded.get('content_kind')} "
                f"verify={verified.get('ok', verified.get('status', verified))}"
            )
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk019() -> Result:
        Client, AuthError = _require_client()
        try:
            client = Client(
                base_url=str(c.base_url).rstrip("/"),
                api_key="ahub_expired_or_invalid_token_xxx",
                max_retries=0,
            )
            client.list_models(limit=1)
            return fail("expected AuthError on invalid API key")
        except AuthError as exc:
            return ok(f"AuthError: {exc}"[:200])
        except Exception as exc:
            if "401" in str(exc):
                return ok(f"401 raised: {exc}"[:200])
            return fail(f"unexpected exception {type(exc).__name__}: {exc}"[:240])

    def sdk020() -> Result:
        """Pagination iterator across >1 page, then retry through a deliberate 429.

        Phase 0 principal limiting applies to Bearer tokens (not X-API-Key), so
        the 429 half uses a login-based Client against a Redis-seeded bucket.
        """
        import hashlib

        try:
            key = _mint_key()
            page_client = _client(api_key=key, max_retries=0)
            for i in range(5):
                page_client.create_model(
                    name=f"sdk-page-{ctx.suffix}-{i}", tags=["sdk-page"]
                )
            ours = [
                m
                for m in _client(api_key=key, max_retries=0).iter_models(
                    limit=2, q=f"sdk-page-{ctx.suffix}"
                )
            ]
            if len(ours) < 3:
                return fail(f"expected >=3 models across pages, got {len(ours)}")

            email = f"sdk-rl-{ctx.suffix}@example.com"
            pwd = "SdkRateLimit123!"
            ctx.ensure_admin()
            _clear_rate_limits()
            reg = c.post(
                "/api/v1/auth/register",
                headers=ctx.admin_headers,
                json={"email": email, "password": pwd, "role": "editor"},
            )
            if reg.status_code not in (200, 201, 409):
                return fail(f"register rl user {reg.status_code} {reg.text[:120]}")
            if ctx.edition == "enterprise" and reg.status_code in (200, 201):
                ctx.ensure_harness_org()
                oid = ctx.created.get("harness_org_id")
                if oid:
                    c.patch(
                        f"/api/v1/enterprise/users/{reg.json()['id']}",
                        headers=ctx.admin_headers,
                        json={"organization_id": oid},
                    )

            Client, _ = _require_client()
            retry_client = Client(
                base_url=str(c.base_url).rstrip("/"),
                max_retries=6,
                backoff_factor=1.0,
            )
            retry_client.login(email, pwd)
            token = retry_client._token
            if not token:
                return fail("login did not return access_token")

            fp = hashlib.sha256(token.encode("utf-8")).hexdigest()
            rl_key = f"rl:api:principal:{fp}"
            limit = int(os.environ.get("AHUB_TEST_API_RATE_LIMIT", "600"))
            window = 60
            now = time.time()
            # Seed members that expire in ~2s so Retry-After stays short.
            score = str(now - (window - 2))
            zadd_args: list[str] = ["ZADD", rl_key]
            for i in range(limit):
                zadd_args.extend([score, f"seed:{i}"])
            seeded = _compose_redis(*zadd_args)
            if seeded.returncode != 0:
                return fail(
                    f"redis seed failed: {(seeded.stderr or seeded.stdout)[:160]}"
                )

            probe = c.get(
                "/api/v1/models",
                headers={"Authorization": f"Bearer {token}"},
                params={"limit": 1},
            )
            if probe.status_code != 429:
                return fail(
                    f"expected 429 after Redis seed, got {probe.status_code} "
                    f"{probe.text[:120]}"
                )
            retry_after = probe.headers.get("Retry-After") or probe.headers.get(
                "retry-after"
            )

            t0 = time.time()
            page = retry_client.list_models(limit=1)
            elapsed = time.time() - t0
            if not isinstance(page, dict):
                return fail(f"retry list_models returned {type(page)}")
            return ok(
                f"paginated {len(ours)} models; retried through 429 "
                f"(Retry-After={retry_after}) in {elapsed:.1f}s"
            )
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk021() -> Result:
        try:
            key = _mint_key()
            proc = _ahub_cmd("model", "list", "--limit", "5", api_key=key)
            if proc.returncode != 0:
                return fail(
                    f"ahub model list rc={proc.returncode} "
                    f"err={proc.stderr[:200]} out={proc.stdout[:120]}"
                )
            data = json.loads(proc.stdout)
            if isinstance(data, dict) and "items" in data:
                return ok(f"ahub model list json items={len(data['items'])}")
            if isinstance(data, list):
                return ok(f"ahub model list json len={len(data)}")
            return fail(
                f"ahub model list expected a list or Page envelope, "
                f"got {type(data).__name__}"
            )
        except Exception as exc:
            return fail(str(exc)[:240])

    def sdk022() -> Result:
        try:
            key = _mint_key()
            proc = _ahub_cmd("search", "-q", "model", api_key=key)
            if proc.returncode != 0:
                return fail(
                    f"ahub search rc={proc.returncode} "
                    f"err={proc.stderr[:200]} out={proc.stdout[:120]}"
                )
            data = json.loads(proc.stdout)
            return ok(f"ahub search json type={type(data).__name__}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def cli001() -> Result:
        """CLI-001: shell out to ``ahub`` (not an in-process import)."""
        try:
            key = _mint_key()
            proc = _ahub_cmd("search", "-q", "model", "-n", "5", api_key=key)
            if proc.returncode != 0:
                return fail(
                    f"ahub search rc={proc.returncode} stderr={proc.stderr[:200]}"
                )
            data = json.loads(proc.stdout)
            return ok(f"subprocess ahub search OK; type={type(data).__name__}")
        except Exception as exc:
            return fail(str(exc)[:240])

    runners["SDK-001"] = sdk001
    runners["SDK-002"] = sdk002
    runners["SDK-003"] = sdk003

    def _make_list(method: str) -> Callable[[], Result]:
        return lambda: _sdk_list(method)

    for tid, method in (
        ("SDK-004", "list_models"),
        ("SDK-009", "list_datasets"),
        ("SDK-011", "list_prompts"),
        ("SDK-016", "list_artifacts"),
        ("SDK-018", "list_modules"),
    ):
        runners[tid] = _make_list(method)
    runners["SDK-005"] = sdk005
    runners["SDK-006"] = sdk006
    runners["SDK-007"] = sdk007
    runners["SDK-008"] = sdk008
    runners["SDK-010"] = sdk010
    runners["SDK-012"] = sdk012
    runners["SDK-013"] = sdk013
    runners["SDK-014"] = sdk014
    runners["SDK-015"] = sdk015
    runners["SDK-017"] = sdk017
    runners["SDK-019"] = sdk019
    runners["SDK-020"] = sdk020
    runners["SDK-021"] = sdk021
    runners["SDK-022"] = sdk022
    runners["CLI-001"] = cli001

    # ------------------------------------------------------------------ DM
    def dm001() -> Result:
        """Assert the live test-stack DB is at Alembic head (migrations applied)."""
        project = os.environ.get("AHUB_DOCKER_PROJECT", "aihub-test")
        compose_file = ROOT / "docker-compose.test.yml"
        if not compose_file.exists():
            compose_file = ROOT / "docker-compose.yml"
        base = [
            "docker",
            "compose",
            "-p",
            project,
            "-f",
            str(compose_file),
            "exec",
            "-T",
            "api",
        ]
        try:
            current = subprocess.run(
                [*base, "alembic", "current"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=60,
            )
            if current.returncode != 0:
                return fail(
                    f"alembic current failed rc={current.returncode}: "
                    f"{(current.stderr or current.stdout)[:240]}"
                )
            heads = subprocess.run(
                [*base, "alembic", "heads"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=60,
            )
            out = (current.stdout or "") + (current.stderr or "")
            head_ids = [
                line.split()[0]
                for line in (heads.stdout or "").splitlines()
                if line.strip() and not line.lower().startswith("failed")
            ]
            if head_ids and not any(h in out for h in head_ids):
                return fail(f"DB not at head. current={out[:200]!r} heads={head_ids}")
            if "(head)" in out or any(h in out for h in head_ids):
                return ok(f"alembic at head: {out.strip()[:160]}")
            return ok(f"alembic current: {out.strip()[:160]}")
        except FileNotFoundError as exc:
            return fail(f"docker/alembic not runnable: {exc}")
        except Exception as exc:
            return fail(str(exc)[:240])

    def dm005() -> Result:
        """Two tenants may register the same model/dataset/prompt name."""
        es = enterprise_skip(ctx, "multi-tenant same asset name")
        if es:
            return es
        ctx.ensure_admin()
        suffix = ctx.suffix
        shared = f"shared-name-{suffix}"
        org_a = c.post(
            "/api/v1/enterprise/organizations",
            headers=ctx.admin_headers,
            json={"name": f"DM Alpha {suffix}", "slug": f"dm-a-{suffix}"},
        )
        org_b = c.post(
            "/api/v1/enterprise/organizations",
            headers=ctx.admin_headers,
            json={"name": f"DM Beta {suffix}", "slug": f"dm-b-{suffix}"},
        )
        if org_a.status_code not in (200, 201) or org_b.status_code not in (200, 201):
            return fail(
                f"org create a={org_a.status_code} {org_a.text[:100]} "
                f"b={org_b.status_code} {org_b.text[:100]}"
            )
        oid_a, oid_b = org_a.json()["id"], org_b.json()["id"]
        email_a = f"dm-a-{suffix}@example.com"
        email_b = f"dm-b-{suffix}@example.com"
        pwd = "DmTenantPass123!"
        for email, oid in ((email_a, oid_a), (email_b, oid_b)):
            reg = c.post(
                "/api/v1/auth/register",
                headers=ctx.admin_headers,
                json={"email": email, "password": pwd, "role": "editor"},
            )
            if reg.status_code not in (200, 201):
                return fail(f"register {email} {reg.status_code}")
            c.patch(
                f"/api/v1/enterprise/users/{reg.json()['id']}",
                headers=ctx.admin_headers,
                json={"organization_id": oid},
            )

        def _login(email: str) -> dict[str, str]:
            code, body = ctx.login(email, pwd)
            if code != 200:
                raise RuntimeError(f"login {email} {code}")
            return {"Authorization": f"Bearer {body['access_token']}"}

        try:
            ha, hb = _login(email_a), _login(email_b)
        except RuntimeError as exc:
            return fail(str(exc))

        created_ids: list[str] = []
        for path, label in (
            ("/api/v1/models", "model"),
            ("/api/v1/datasets", "dataset"),
            ("/api/v1/prompts", "prompt"),
        ):
            for headers, tenant in ((ha, "A"), (hb, "B")):
                r = c.post(
                    path,
                    headers=headers,
                    json={
                        "name": shared,
                        "description": f"{label}-{tenant}",
                        "tags": ["dm005"],
                    },
                )
                if r.status_code not in (200, 201):
                    return fail(
                        f"{label} tenant {tenant} create {r.status_code} {r.text[:160]}"
                    )
                created_ids.append(r.json()["id"])

        la = c.get("/api/v1/models", headers=ha, params={"limit": 100, "q": shared})
        lb = c.get("/api/v1/models", headers=hb, params={"limit": 100, "q": shared})
        if la.status_code != 200 or lb.status_code != 200:
            return fail(f"list a={la.status_code} b={lb.status_code}")

        def _ids(payload: Any) -> set[str]:
            rows = (
                payload["items"]
                if isinstance(payload, dict) and "items" in payload
                else payload
            )
            return {row["id"] for row in rows if shared in (row.get("name") or "")}

        ids_a, ids_b = _ids(la.json()), _ids(lb.json())
        if ids_a & ids_b:
            return fail(f"cross-tenant model leak: {ids_a & ids_b}")
        return ok(f"six creates OK; tenant lists disjoint; ids={len(created_ids)}")

    runners["DM-001"] = dm001
    runners["DM-005"] = dm005
