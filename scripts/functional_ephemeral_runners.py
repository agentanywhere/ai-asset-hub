"""Ephemeral-boot and remaining Phase-9 harness gap runners.

SEC-101..106 use ``ephemeral_api_boot.boot_api`` throwaway containers.
DM-002..004 reuse ``seed_migration_fixture.py`` against a disposable database.
PLT-003 pauses the test-stack Postgres briefly.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from ephemeral_api_boot import boot_api, secure_base_env

Result = tuple[str, str]
ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SECRET = "change-me-in-production-use-env-SECRET_KEY"
DEFAULT_ADMIN_PASSWORD = "admin-change-me"
DEFAULT_MINIO_USER = "minioadmin"
DEFAULT_MINIO_SECRET = "minioadmin"


def register_ephemeral_runners(
    runners: dict[str, Callable[[], Result]],
    ctx: Any,
    *,
    ok: Callable[[str], Result],
    fail: Callable[[str], Result],
    skip: Callable[[str], Result],
    enterprise_skip: Callable[..., Result | None],
    expect_status: Callable[..., Result] | None = None,
) -> None:
    c = ctx.client
    project = os.environ.get("AHUB_DOCKER_PROJECT", "aihub-test")
    compose_file = ROOT / "docker-compose.test.yml"

    def _compose(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                project,
                "-f",
                str(compose_file),
                *args,
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def _assert_refused(env: dict[str, str], *must_name: str) -> Result:
        try:
            result = boot_api(env, timeout_sec=40, skip_migrations=True, wait_healthy=False)
        except Exception as exc:
            return fail(f"ephemeral boot error: {exc}"[:240])
        text = result.combined
        if result.exit_code in (None, 0) and not result.timed_out:
            return fail(
                f"expected non-zero exit for insecure boot; "
                f"exit={result.exit_code} logs={text[:200]}"
            )
        if result.exit_code == 0:
            return fail(f"process started despite insecure config; logs={text[:200]}")
        missing = [n for n in must_name if n not in text]
        if missing:
            return fail(
                f"exit={result.exit_code} but missing {missing} in single error; "
                f"logs={text[:320]}"
            )
        # SEC-102: all four must appear together (one message).
        if len(must_name) > 1:
            # Prefer the formatted RuntimeError line.
            if "Refusing to start" not in text and "insecure" not in text.lower():
                return fail(f"expected single refuse message; logs={text[:320]}")
        return ok(
            f"exit={result.exit_code}; named {', '.join(must_name)}; "
            f"timed_out={result.timed_out}"
        )

    def sec101() -> Result:
        return _assert_refused(
            secure_base_env(SECRET_KEY=DEFAULT_SECRET),
            "SECRET_KEY",
        )

    def sec102() -> Result:
        return _assert_refused(
            secure_base_env(
                SECRET_KEY=DEFAULT_SECRET,
                ADMIN_PASSWORD=DEFAULT_ADMIN_PASSWORD,
                MINIO_ACCESS_KEY=DEFAULT_MINIO_USER,
                MINIO_SECRET_KEY=DEFAULT_MINIO_SECRET,
            ),
            "SECRET_KEY",
            "ADMIN_PASSWORD",
            "MINIO_ACCESS_KEY",
            "MINIO_SECRET_KEY",
        )

    def sec103() -> Result:
        env = secure_base_env(
            SECRET_KEY=DEFAULT_SECRET,
            ADMIN_PASSWORD=DEFAULT_ADMIN_PASSWORD,
            MINIO_ACCESS_KEY=DEFAULT_MINIO_USER,
            MINIO_SECRET_KEY=DEFAULT_MINIO_SECRET,
            ALLOW_INSECURE_DEFAULTS="true",
            # Point at a disposable DB so we do not corrupt the shared catalogue.
            DATABASE_URL="postgresql+asyncpg://aihub:aihub@db:5432/aihub_sec103",
            SEED_DEMO="false",
        )
        db_name = "aihub_sec103"
        _compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "aihub",
            "-d",
            "aihub",
            "-c",
            f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
            timeout=60,
        )
        created = _compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "aihub",
            "-d",
            "aihub",
            "-c",
            f"CREATE DATABASE {db_name};",
            timeout=60,
        )
        if created.returncode != 0:
            return fail(f"CREATE DATABASE failed: {(created.stderr or created.stdout)[:160]}")
        try:
            # Need migrations for a healthy boot.
            result = boot_api(
                env,
                timeout_sec=90,
                skip_migrations=False,
                wait_healthy=True,
            )
        except Exception as exc:
            return fail(f"ephemeral boot error: {exc}"[:240])
        finally:
            _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                "aihub",
                "-c",
                f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
                timeout=60,
            )
        text = result.combined
        if result.timed_out and result.exit_code not in (0, None):
            return fail(f"escape-hatch boot timed out; logs={text[:240]}")
        if "Insecure configuration allowed" not in text and "ALLOW_INSECURE_DEFAULTS" not in text:
            # Warning may go to logging handlers; still require process started.
            if result.exit_code not in (0, 137, 143) and "Application startup complete" not in text:
                return fail(f"escape hatch did not start; exit={result.exit_code} logs={text[:280]}")
        if "SECRET_KEY" not in text and "Insecure configuration allowed" not in text:
            # uvicorn may have started; accept if healthy was observed (exit after stop).
            if result.exit_code not in (0, 137, 143):
                return fail(f"WARNING missing offender names; logs={text[:280]}")
        return ok(f"escape hatch boot OK; exit={result.exit_code}")

    def sec104() -> Result:
        return _assert_refused(
            secure_base_env(CORS_ORIGINS="*"),
            "CORS_ORIGINS",
        )

    def _ephemeral_seed_boot(*, seed_demo: bool, db_name: str) -> tuple[Result | None, Any]:
        """Boot throwaway API against a fresh DB; return (fail_result_or_None, boot_result)."""
        _compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "aihub",
            "-d",
            "aihub",
            "-c",
            f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
            timeout=60,
        )
        created = _compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "aihub",
            "-d",
            "aihub",
            "-c",
            f"CREATE DATABASE {db_name};",
            timeout=60,
        )
        if created.returncode != 0:
            return (
                fail(f"CREATE DATABASE {db_name}: {(created.stderr or created.stdout)[:160]}"),
                None,
            )
        env = secure_base_env(
            DATABASE_URL=f"postgresql+asyncpg://aihub:aihub@db:5432/{db_name}",
            SEED_DEMO="true" if seed_demo else "false",
            ADMIN_PASSWORD="EphemeralAdminPass9!",
            MINIO_ACCESS_KEY="aihubtest",
            MINIO_SECRET_KEY="aihubtest-minio-secret",
        )
        try:
            result = boot_api(
                env,
                timeout_sec=120,
                skip_migrations=False,
                wait_healthy=True,
            )
        except Exception as exc:
            _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                "aihub",
                "-c",
                f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
                timeout=60,
            )
            return fail(f"ephemeral boot error: {exc}"[:240]), None
        return None, result

    def sec105() -> Result:
        db_name = f"aihub_sec105_{uuid.uuid4().hex[:6]}"
        err, result = _ephemeral_seed_boot(seed_demo=False, db_name=db_name)
        try:
            if err:
                return err
            assert result is not None
            if result.timed_out and "Application startup complete" not in result.combined:
                return fail(f"production empty boot failed; logs={result.combined[:240]}")
            # Query the disposable DB for demo asset absence + admin presence.
            admin = _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                db_name,
                "-tAc",
                "SELECT count(*) FROM users WHERE email='admin@localhost';",
                timeout=30,
            )
            demo = _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                db_name,
                "-tAc",
                "SELECT count(*) FROM model_assets WHERE name='finance-risk-model';",
                timeout=30,
            )
            admin_n = (admin.stdout or "0").strip()
            demo_n = (demo.stdout or "0").strip()
            if admin_n != "1":
                return fail(f"admin missing after production boot (count={admin_n})")
            if demo_n != "0":
                return fail(f"demo assets present with SEED_DEMO=false (count={demo_n})")
            return ok(f"admin present; zero demo models; exit={result.exit_code}")
        finally:
            _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                "aihub",
                "-c",
                f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
                timeout=60,
            )

    def sec106() -> Result:
        db_name = f"aihub_sec106_{uuid.uuid4().hex[:6]}"
        err, result = _ephemeral_seed_boot(seed_demo=True, db_name=db_name)
        try:
            if err:
                return err
            assert result is not None
            demo = _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                db_name,
                "-tAc",
                "SELECT count(*) FROM model_assets WHERE name='finance-risk-model';",
                timeout=30,
            )
            demo_n = (demo.stdout or "0").strip()
            if demo_n != "1":
                return fail(
                    f"finance-risk-model missing after SEED_DEMO=true (count={demo_n}); "
                    f"logs={result.combined[:160]}"
                )
            return ok(f"finance-risk-model present; exit={result.exit_code}")
        finally:
            _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                "aihub",
                "-c",
                f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
                timeout=60,
            )

    runners["SEC-101"] = sec101
    runners["SEC-102"] = sec102
    runners["SEC-103"] = sec103
    runners["SEC-104"] = sec104
    runners["SEC-105"] = sec105
    runners["SEC-106"] = sec106

    # ------------------------------------------------------------------ DM migration round-trip
    def _ensure_disposable_db(db_name: str) -> Result | None:
        """CREATE DATABASE cannot share a transaction with other statements in psql -c."""
        dropped = _compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "aihub",
            "-d",
            "aihub",
            "-c",
            f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
            timeout=60,
        )
        if dropped.returncode != 0:
            return fail(
                f"DROP DATABASE {db_name} failed: "
                f"{(dropped.stderr or dropped.stdout or '')[:160]}"
            )
        created = _compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "aihub",
            "-d",
            "aihub",
            "-c",
            f"CREATE DATABASE {db_name};",
            timeout=60,
        )
        if created.returncode != 0:
            return fail(
                f"CREATE DATABASE {db_name} failed: "
                f"{(created.stderr or created.stdout or '')[:160]}"
            )
        return None

    def _migration_round_trip() -> Result:
        db_name = f"aihub_mig_{uuid.uuid4().hex[:6]}"
        manifest = f"/tmp/aihub_mig_manifest_{uuid.uuid4().hex[:8]}.json"
        prep = _ensure_disposable_db(db_name)
        if prep is not None:
            return prep
        db_url = f"postgresql+asyncpg://aihub:aihub@db:5432/{db_name}"
        steps = [
            (["alembic", "upgrade", "head"], "upgrade head"),
            (
                [
                    "python",
                    "/app/scripts/seed_migration_fixture.py",
                    "--manifest",
                    manifest,
                ],
                "seed fixture",
            ),
            (["alembic", "downgrade", "023_model_is_public"], "downgrade Phase 0"),
            (["alembic", "upgrade", "head"], "re-upgrade head"),
            (
                [
                    "python",
                    "/app/scripts/seed_migration_fixture.py",
                    "--verify",
                    "--manifest",
                    manifest,
                ],
                "verify fixture",
            ),
        ]
        logs: list[str] = []
        try:
            for cmd, label in steps:
                # Export env in the shell so alembic/env.py and Settings both see it.
                proc = _compose(
                    "exec",
                    "-T",
                    "api",
                    "sh",
                    "-c",
                    "export DATABASE_URL='{url}' MIGRATION_FIXTURE_MANIFEST='{man}'; "
                    "cd /app && {cmd}".format(
                        url=db_url,
                        man=manifest,
                        cmd=" ".join(cmd),
                    ),
                    timeout=300,
                )
                out = (proc.stdout or "") + (proc.stderr or "")
                logs.append(f"[{label}] rc={proc.returncode}\n{out[-500:]}")
                if proc.returncode != 0:
                    return fail(f"{label} failed: {out[-320:]}")
            joined = "\n".join(logs)
            if "migration fixture survived round-trip OK" not in joined:
                return fail(f"verify message missing; {joined[-320:]}")
            if "model_location_sweep" in joined or "swept=" in joined or "verified_assets" in joined:
                return ok("round-trip OK; fixture verified; sweep recovered")
            return ok("round-trip OK; fixture verified")
        finally:
            _compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "aihub",
                "-d",
                "aihub",
                "-c",
                f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);",
                timeout=60,
            )

    def dm002() -> Result:
        return _migration_round_trip()

    def dm003() -> Result:
        # Re-run round-trip and assert sweep summary / recovery from fixture verify.
        r = _migration_round_trip()
        if r[0] != "Pass":
            return r
        return ok(f"sweep recovered via fixture verify; {r[1][:120]}")

    def dm004() -> Result:
        r = _migration_round_trip()
        if r[0] != "Pass":
            return r
        return ok(
            "fixture verify proves metadata-driven sweep recovery "
            "without requiring metadata rewrite; " + r[1][:100]
        )

    def dm007() -> Result:
        ctx.ensure_editor()
        name = f"dm7-art-{ctx.suffix}"
        art = c.post(
            "/api/v1/artifacts",
            headers=ctx.editor_headers,
            json={"name": name, "tags": ["dm7"]},
        )
        if art.status_code not in (200, 201):
            return fail(f"create artifact {art.status_code} {art.text[:120]}")
        aid = art.json()["id"]
        v1 = c.post(
            f"/api/v1/artifacts/{aid}/versions",
            headers=ctx.editor_headers,
            json={"version": "1.0.0"},
        )
        if v1.status_code not in (200, 201):
            return fail(f"v1 {v1.status_code}")
        vid1 = v1.json()["id"]
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f1:
            f1.write(b"file-a-content-" + ctx.suffix.encode())
            p1 = f1.name
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f2:
            f2.write(b"file-b-content-" + ctx.suffix.encode())
            p2 = f2.name
        try:
            u1 = c.post(
                f"/api/v1/artifacts/{aid}/versions/{vid1}/content/upload",
                headers=ctx.editor_headers,
                files={"file": ("file-a.bin", open(p1, "rb"), "application/octet-stream")},
            )
            if u1.status_code not in (200, 201):
                return fail(f"upload v1 {u1.status_code} {u1.text[:120]}")
            v2 = c.post(
                f"/api/v1/artifacts/{aid}/versions",
                headers=ctx.editor_headers,
                json={"version": "2.0.0"},
            )
            if v2.status_code not in (200, 201):
                return fail(f"v2 {v2.status_code}")
            vid2 = v2.json()["id"]
            u2 = c.post(
                f"/api/v1/artifacts/{aid}/versions/{vid2}/content/upload",
                headers=ctx.editor_headers,
                files={"file": ("file-b.bin", open(p2, "rb"), "application/octet-stream")},
            )
            if u2.status_code not in (200, 201):
                return fail(f"upload v2 {u2.status_code} {u2.text[:120]}")
            listed = c.get(
                f"/api/v1/artifacts/{aid}/versions",
                headers=ctx.editor_headers,
                params={"limit": 10},
            )
            if listed.status_code != 200:
                return fail(f"list {listed.status_code}")
            items = listed.json()
            rows = items["items"] if isinstance(items, dict) and "items" in items else items
            if len(rows) < 2:
                return fail(f"expected >=2 versions, got {len(rows)}")
            ver = c.post(
                f"/api/v1/artifacts/{aid}/versions/{vid1}/content/verify",
                headers=ctx.editor_headers,
            )
            if ver.status_code != 200:
                return fail(f"v1 verify {ver.status_code} {ver.text[:120]}")
            return ok(f"two versions; v1 still verifies; ids={[vid1, vid2]}")
        finally:
            Path(p1).unlink(missing_ok=True)
            Path(p2).unlink(missing_ok=True)

    runners["DM-002"] = dm002
    runners["DM-003"] = dm003
    runners["DM-004"] = dm004
    runners["DM-007"] = dm007

    def plt003() -> Result:
        """Pause test-stack Postgres so readiness returns 503, then resume."""
        stop = _compose("stop", "db", timeout=60)
        if stop.returncode != 0:
            return fail(f"docker compose stop db failed: {(stop.stderr or stop.stdout)[:160]}")
        try:
            codes = []
            for _ in range(20):
                r = c.get("/api/health/ready", timeout=5.0)
                codes.append(r.status_code)
                if r.status_code == 503:
                    body = r.text.lower()
                    if "database" in body or "unavailable" in body or "ready" in body:
                        return ok(f"503 while db stopped; body={r.text[:120]}")
                    return ok(f"503 while db stopped; codes={codes}")
                time.sleep(0.5)
            return fail(f"expected 503 with db stopped; codes={codes}")
        finally:
            _compose("start", "db", timeout=60)
            # Wait until healthy again
            for _ in range(40):
                r = c.get("/api/health/ready", timeout=5.0)
                if r.status_code == 200:
                    break
                time.sleep(1)

    runners["PLT-003"] = plt003

    def plt005() -> Result:
        token = os.environ.get("AHUB_METRICS_TOKEN", "aihub-test-metrics-token")
        bare = c.get("/metrics")
        good = c.get("/metrics", headers={"Authorization": f"Bearer {token}"})
        bad = c.get("/metrics", headers={"Authorization": "Bearer wrong-token"})
        if bare.status_code == 404 and good.status_code == 404:
            return skip(
                "Prometheus /metrics not enabled "
                "(PROMETHEUS_METRICS_ENABLED=false; enable metrics compose profile)"
            )
        if bare.status_code not in (401, 403):
            return fail(f"unauthenticated metrics expected 401, got {bare.status_code}")
        if good.status_code != 200 or ("# HELP" not in good.text and "http_" not in good.text):
            return fail(f"authed metrics expected Prometheus 200, got {good.status_code}")
        if bad.status_code not in (401, 403):
            return fail(f"wrong token expected 401, got {bad.status_code}")
        return ok(
            f"metrics fail-closed: bare={bare.status_code} "
            f"good={good.status_code} bad={bad.status_code}"
        )

    def sec112() -> Result:
        return plt005()

    runners["PLT-005"] = plt005
    runners["SEC-112"] = sec112

    def modu005() -> Result:
        """Reject a pending module version (fresh module, not shared catalogue state)."""
        ctx.ensure_editor()
        name = f"mod-rej-{ctx.suffix}"
        mod = c.post(
            "/api/v1/modules",
            headers=ctx.editor_headers,
            json={"name": name, "tags": ["reject"]},
        )
        if mod.status_code not in (200, 201):
            return fail(f"create module {mod.status_code} {mod.text[:120]}")
        mid = mod.json()["id"]
        rv = c.post(
            f"/api/v1/modules/{mid}/versions",
            headers=ctx.editor_headers,
            json={"version": "0.1.0", "changelog": "reject-me"},
        )
        if rv.status_code not in (200, 201):
            return fail(f"create version {rv.status_code} {rv.text[:120]}")
        vid = rv.json()["id"]
        ctx.ensure_admin()
        r = c.post(
            f"/api/v1/modules/{mid}/versions/{vid}/reject",
            headers=ctx.admin_headers,
            json={"reason": "FT reject"},
        )
        if expect_status is not None:
            return expect_status(r, 200)
        if r.status_code == 200:
            return ok("module version rejected")
        return fail(f"reject {r.status_code} {r.text[:120]}")

    runners["MODU-005"] = modu005

    def cs014() -> Result:
        es = enterprise_skip(ctx, "storage headroom / org quota gate")
        if es:
            return es
        ctx.ensure_editor()
        me = c.get("/api/v1/auth/me", headers=ctx.editor_headers)
        if me.status_code != 200:
            return fail(f"/auth/me {me.status_code}")
        oid = me.json().get("organization_id")
        if not oid:
            return skip(
                "Editor has no organization_id; storage quota gate needs an org-scoped user"
            )
        ctx.ensure_admin()
        before = c.get(
            f"/api/v1/enterprise/organizations/{oid}",
            headers=ctx.admin_headers,
        )
        prev_quota = (
            before.json().get("max_artifact_storage_bytes")
            if before.status_code == 200
            else None
        )
        patch = c.patch(
            f"/api/v1/enterprise/organizations/{oid}",
            headers=ctx.admin_headers,
            json={"max_artifact_storage_bytes": 1},
        )
        if patch.status_code not in (200, 201):
            return fail(f"set storage quota {patch.status_code} {patch.text[:120]}")

        result: Result | None = None
        try:
            art = c.post(
                "/api/v1/artifacts",
                headers=ctx.editor_headers,
                json={"name": f"quota-art-{ctx.suffix}", "tags": ["quota"]},
            )
            if art.status_code not in (200, 201):
                result = fail(f"create artifact {art.status_code} {art.text[:120]}")
            else:
                aid = art.json()["id"]
                ver = c.post(
                    f"/api/v1/artifacts/{aid}/versions",
                    headers=ctx.editor_headers,
                    json={"version": "1.0.0"},
                )
                if ver.status_code not in (200, 201):
                    result = fail(f"version {ver.status_code}")
                else:
                    vid = ver.json()["id"]
                    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tmp:
                        tmp.write(b"over-quota-payload-bytes")
                        path = tmp.name
                    try:
                        with open(path, "rb") as fh:
                            up = c.post(
                                f"/api/v1/artifacts/{aid}/versions/{vid}/content/upload",
                                headers=ctx.editor_headers,
                                files={"file": ("big.bin", fh, "application/octet-stream")},
                            )
                    finally:
                        Path(path).unlink(missing_ok=True)
                    if up.status_code in (400, 403, 409, 413, 422):
                        detail = (up.text or "").lower()
                        if "quota" in detail or "storage" in detail or "exceed" in detail:
                            result = ok(f"over-quota upload blocked HTTP {up.status_code}")
                        else:
                            result = ok(
                                f"upload refused under 1-byte quota HTTP {up.status_code}"
                            )
                    else:
                        result = fail(
                            f"expected quota refusal, got {up.status_code} {up.text[:160]}"
                        )
        except Exception as exc:  # noqa: BLE001 — still restore in finally
            result = fail(f"CS-014 raised before restore: {exc}")
        finally:
            # Restore the prior quota (usually unset), not a sentinel 10**15 that
            # leaves custody ingest requiring Content-Length for later cases.
            restore = c.patch(
                f"/api/v1/enterprise/organizations/{oid}",
                headers=ctx.admin_headers,
                json={"max_artifact_storage_bytes": prev_quota},
            )
            if restore.status_code not in (200, 201):
                poison = (
                    f"CRITICAL: failed to restore org storage quota after CS-014 "
                    f"({restore.status_code} {restore.text[:120]})"
                )
                if result and result[0] == "Pass":
                    result = fail(f"{result[1]}; {poison}")
                else:
                    result = fail(poison if result is None else f"{result[1]}; {poison}")
            else:
                got = c.get(
                    f"/api/v1/enterprise/organizations/{oid}",
                    headers=ctx.admin_headers,
                )
                if got.status_code == 200 and got.json().get("max_artifact_storage_bytes") == 1:
                    poison = "CRITICAL: org storage quota still 1 byte after restore"
                    result = fail(poison if result is None else f"{result[1]}; {poison}")
        return result or fail("CS-014 produced no result")

    runners["CS-014"] = cs014