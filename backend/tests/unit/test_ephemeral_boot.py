"""Contract tests for scripts/ephemeral_api_boot.py (mocked Docker)."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from ephemeral_api_boot import (  # noqa: E402
    BootResult,
    EphemeralBootError,
    boot_api,
    find_free_port,
    secure_base_env,
)


def test_find_free_port_allocates_bindable_port():
    port = find_free_port()
    assert isinstance(port, int)
    assert 1024 < port < 65535
    # Second call should also succeed (port was released).
    assert find_free_port() > 0


def test_secure_base_env_passes_overrides():
    env = secure_base_env(SECRET_KEY="change-me-in-production-use-env-SECRET_KEY", DEBUG="false")
    assert env["SECRET_KEY"] == "change-me-in-production-use-env-SECRET_KEY"
    assert env["ALLOW_INSECURE_DEFAULTS"] == "false"
    assert env["ADMIN_PASSWORD"] != "admin-change-me"


def _fake_docker_factory(states: list[str], exit_code: int = 1, logs: str = "SECRET_KEY boom"):
    """Build a side_effect for subprocess.run that simulates docker CLI."""

    def _run(cmd, **kwargs):
        assert cmd[0] == "docker"
        args = cmd[1:]
        result = MagicMock()
        result.returncode = 0
        result.stdout = ""
        result.stderr = ""
        if args[:1] == ["network"] and "inspect" in args:
            result.returncode = 1  # no shared network in unit test
            return result
        if args[:1] == ["image"] and "inspect" in args:
            result.returncode = 0
            return result
        if args[:1] == ["run"]:
            result.stdout = "cid-deadbeef\n"
            return result
        if args[:1] == ["inspect"] and "{{.State.Status}}" in args:
            result.stdout = (states.pop(0) if states else "exited") + "\n"
            return result
        if args[:1] == ["inspect"] and "{{.State.ExitCode}}" in args:
            result.stdout = f"{exit_code}\n"
            return result
        if args[:1] == ["logs"]:
            result.stdout = logs
            return result
        if args[:1] == ["rm"] or args[:1] == ["stop"]:
            return result
        return result

    return _run


def test_boot_api_passes_env_and_cleans_up_on_exit():
    states = ["running", "exited"]
    removed: list[str] = []

    def _run(cmd, **kwargs):
        result = _fake_docker_factory(states, exit_code=1, logs="Refusing SECRET_KEY")(cmd, **kwargs)
        if cmd[1:2] == ["rm"]:
            removed.append(cmd[-1])
        if cmd[1:2] == ["run"]:
            # Env flags must be present
            joined = " ".join(cmd)
            assert "-e SECRET_KEY=change-me-in-production-use-env-SECRET_KEY" in joined
            assert "--entrypoint" in cmd
            assert "uvicorn" in cmd
        return result

    with patch("ephemeral_api_boot.subprocess.run", side_effect=_run):
        with patch("ephemeral_api_boot.resolve_api_image", return_value="aihub-test-api:latest"):
            result = boot_api(
                secure_base_env(SECRET_KEY="change-me-in-production-use-env-SECRET_KEY"),
                timeout_sec=5,
                network="",
            )

    assert isinstance(result, BootResult)
    assert result.exit_code == 1
    assert "SECRET_KEY" in result.combined
    assert result.port > 0
    assert removed, "container must be force-removed"


def test_boot_api_timeout_still_cleans_up():
    removed: list[str] = []

    def _run(cmd, **kwargs):
        args = cmd[1:]
        result = MagicMock()
        result.returncode = 0
        result.stdout = ""
        result.stderr = ""
        if args[:1] == ["network"]:
            result.returncode = 1
            return result
        if args[:1] == ["run"]:
            result.stdout = "cid-timeout\n"
            return result
        if args[:1] == ["inspect"] and "Status" in " ".join(args):
            result.stdout = "running\n"
            return result
        if args[:1] == ["inspect"] and "ExitCode" in " ".join(args):
            result.stdout = "137\n"
            return result
        if args[:1] == ["logs"]:
            result.stdout = "still starting"
            return result
        if args[:1] == ["rm"]:
            removed.append(cmd[-1])
            return result
        if args[:1] == ["stop"]:
            return result
        return result

    with patch("ephemeral_api_boot.subprocess.run", side_effect=_run):
        with patch("ephemeral_api_boot.resolve_api_image", return_value="aihub-test-api:latest"):
            with patch("ephemeral_api_boot.time.sleep", return_value=None):
                # Force immediate timeout by setting deadline in the past via tiny timeout
                # and advancing time — simpler: patch time.time
                times = [1000.0, 1000.1, 1050.0, 1050.1, 1050.2, 1050.3]

                def _time():
                    return times.pop(0) if times else 1100.0

                with patch("ephemeral_api_boot.time.time", side_effect=_time):
                    result = boot_api(
                        secure_base_env(),
                        timeout_sec=1,
                        network="",
                    )

    assert result.timed_out is True
    assert removed, "timeout path must still remove the container"


def test_boot_api_cleans_up_when_docker_run_fails():
    def _run(cmd, **kwargs):
        result = MagicMock()
        if cmd[1:2] == ["network"]:
            result.returncode = 1
            result.stdout = ""
            result.stderr = ""
            return result
        if cmd[1:2] == ["run"]:
            result.returncode = 125
            result.stdout = ""
            result.stderr = "cannot start"
            return result
        if cmd[1:2] == ["rm"]:
            result.returncode = 0
            result.stdout = ""
            result.stderr = ""
            return result
        result.returncode = 0
        result.stdout = ""
        result.stderr = ""
        return result

    with patch("ephemeral_api_boot.subprocess.run", side_effect=_run):
        with patch("ephemeral_api_boot.resolve_api_image", return_value="aihub-test-api:latest"):
            with pytest.raises(EphemeralBootError, match="docker run failed"):
                boot_api(secure_base_env(), network="")
