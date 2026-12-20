"""Throwaway API container boot helper for Phase 0 startup-guard cases.

Starts an isolated container (not the shared ``aihub-test`` API service) with a
caller-supplied environment, captures stdout/stderr/exit code, and always
removes the container — even when the caller raises or the boot times out.
"""
from __future__ import annotations

import socket
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IMAGE_CANDIDATES = (
    "aihub-test-api:latest",
    "aihub-test-api",
)
DEFAULT_NETWORK = "aihub-test_default"


@dataclass
class BootResult:
    """Outcome of a single throwaway API boot."""

    exit_code: int | None
    stdout: str
    stderr: str
    port: int
    container_id: str | None
    container_name: str
    timed_out: bool
    logs: str = field(default="")

    @property
    def combined(self) -> str:
        return "\n".join(
            part for part in (self.logs, self.stdout, self.stderr) if part
        )


class EphemeralBootError(RuntimeError):
    """Raised when Docker cannot start or clean up the throwaway container."""


def find_free_port(host: str = "127.0.0.1") -> int:
    """Allocate an unused TCP port on the host."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        sock.listen(1)
        return int(sock.getsockname()[1])


def resolve_api_image(explicit: str | None = None) -> str:
    """Return a local image tag suitable for ``docker run``."""
    if explicit:
        return explicit
    for tag in DEFAULT_IMAGE_CANDIDATES:
        proc = subprocess.run(
            ["docker", "image", "inspect", tag],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode == 0:
            return tag
    # Build once from the backend Dockerfile so SEC runners can still run.
    tag = "aihub-ephemeral-api:local"
    build = subprocess.run(
        [
            "docker",
            "build",
            "-t",
            tag,
            "-f",
            str(ROOT / "backend" / "Dockerfile"),
            str(ROOT / "backend"),
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    if build.returncode != 0:
        raise EphemeralBootError(
            "No API image available and docker build failed:\n"
            f"{(build.stderr or build.stdout)[-800:]}"
        )
    return tag


def _docker(*args: str, timeout: float = 120.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _force_remove(container_id: str | None, name: str) -> None:
    targets = [t for t in (container_id, name) if t]
    for target in targets:
        _docker("rm", "-f", target, timeout=60)


def boot_api(
    env: Mapping[str, str],
    *,
    timeout_sec: float = 45.0,
    image: str | None = None,
    network: str | None = None,
    skip_migrations: bool = True,
    wait_healthy: bool = False,
    healthy_path: str = "/api/health",
    publish_port: bool = True,
) -> BootResult:
    """Start a throwaway API container with ``env`` and return ``BootResult``.

    Parameters
    ----------
    env:
        Environment variables injected into the container (string values only).
    timeout_sec:
        Wall-clock budget for exit (refuse-to-start) or health (wait_healthy).
    skip_migrations:
        When True (default), override the image entrypoint and run uvicorn
        directly so startup guards fail fast without Alembic.
    wait_healthy:
        When True, wait until ``healthy_path`` returns HTTP 200, then stop the
        container (used for escape-hatch / seed boots that must stay up).
    network:
        Optional Docker network (defaults to ``aihub-test_default`` when that
        network exists so the throwaway API can reach db/redis/seaweedfs).
    """
    port = find_free_port() if publish_port else 0
    name = f"aihub-ephemeral-{uuid.uuid4().hex[:10]}"
    img = resolve_api_image(image)
    net = network
    if net is None:
        inspect = _docker("network", "inspect", DEFAULT_NETWORK, timeout=15)
        if inspect.returncode == 0:
            net = DEFAULT_NETWORK

    cmd: list[str] = [
        "run",
        "-d",
        "--name",
        name,
    ]
    if publish_port:
        cmd.extend(["-p", f"{port}:8000"])
    if net:
        cmd.extend(["--network", net])
    for key, value in env.items():
        cmd.extend(["-e", f"{key}={value}"])

    if skip_migrations:
        cmd.extend(
            [
                "--entrypoint",
                "uvicorn",
                img,
                "app.main:app",
                "--host",
                "0.0.0.0",
                "--port",
                "8000",
            ]
        )
    else:
        cmd.append(img)

    container_id: str | None = None
    timed_out = False
    exit_code: int | None = None
    stdout = ""
    stderr = ""
    logs = ""

    try:
        started = _docker(*cmd, timeout=120)
        if started.returncode != 0:
            raise EphemeralBootError(
                f"docker run failed: {(started.stderr or started.stdout)[:600]}"
            )
        container_id = (started.stdout or "").strip() or None

        deadline = time.time() + timeout_sec
        if wait_healthy:
            import urllib.error
            import urllib.request

            healthy = False
            while time.time() < deadline:
                # Container may have crashed before becoming healthy.
                state = _docker("inspect", "-f", "{{.State.Status}}", name, timeout=15)
                status = (state.stdout or "").strip()
                if status == "exited":
                    code = _docker(
                        "inspect", "-f", "{{.State.ExitCode}}", name, timeout=15
                    )
                    try:
                        exit_code = int((code.stdout or "1").strip())
                    except ValueError:
                        exit_code = 1
                    break
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}{healthy_path}", timeout=2
                    ) as resp:
                        if resp.status == 200:
                            healthy = True
                            exit_code = 0
                            break
                except (urllib.error.URLError, TimeoutError, OSError):
                    pass
                time.sleep(0.5)
            if not healthy and exit_code is None:
                timed_out = True
                exit_code = None
            # Stop a healthy (or hung) container so we can collect an exit code.
            _docker("stop", "-t", "2", name, timeout=30)
            if exit_code is None:
                code = _docker(
                    "inspect", "-f", "{{.State.ExitCode}}", name, timeout=15
                )
                try:
                    exit_code = int((code.stdout or "0").strip())
                except ValueError:
                    exit_code = 0
        else:
            # Wait for refuse-to-start exits.
            while time.time() < deadline:
                state = _docker("inspect", "-f", "{{.State.Status}}", name, timeout=15)
                status = (state.stdout or "").strip()
                if status == "exited":
                    code = _docker(
                        "inspect", "-f", "{{.State.ExitCode}}", name, timeout=15
                    )
                    try:
                        exit_code = int((code.stdout or "1").strip())
                    except ValueError:
                        exit_code = 1
                    break
                time.sleep(0.25)
            else:
                timed_out = True
                _docker("stop", "-t", "1", name, timeout=30)
                code = _docker(
                    "inspect", "-f", "{{.State.ExitCode}}", name, timeout=15
                )
                try:
                    exit_code = int((code.stdout or "137").strip())
                except ValueError:
                    exit_code = 137

        log_proc = _docker("logs", name, timeout=30)
        logs = (log_proc.stdout or "") + (log_proc.stderr or "")
        stdout = log_proc.stdout or ""
        stderr = log_proc.stderr or ""
    finally:
        _force_remove(container_id, name)

    return BootResult(
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        port=port,
        container_id=container_id,
        container_name=name,
        timed_out=timed_out,
        logs=logs,
    )


def secure_base_env(**overrides: str) -> dict[str, str]:
    """Baseline secure env for refuse-to-start boots (no insecure defaults)."""
    base = {
        "DEBUG": "false",
        "TESTING": "false",
        "ALLOW_INSECURE_DEFAULTS": "false",
        "SECRET_KEY": "ephemeral-secure-secret-key-not-default-9f3a",
        "ADMIN_EMAIL": "admin@localhost",
        "ADMIN_PASSWORD": "EphemeralAdminPass9!",
        "MINIO_ACCESS_KEY": "ephemeralminio",
        "MINIO_SECRET_KEY": "ephemeral-minio-secret-9f3a",
        "MINIO_ENDPOINT": "seaweedfs:9000",
        "MINIO_SECURE": "false",
        "DATABASE_URL": "postgresql+asyncpg://aihub:aihub@db:5432/aihub",
        "REDIS_URL": "redis://redis:6379/0",
        "CORS_ORIGINS": "http://localhost:19000",
        "EDITION": "community",
        "LICENSE_ENFORCEMENT": "false",
        "SEED_DEMO": "false",
        "PROMETHEUS_METRICS_ENABLED": "false",
    }
    base.update({k: str(v) for k, v in overrides.items()})
    return base
