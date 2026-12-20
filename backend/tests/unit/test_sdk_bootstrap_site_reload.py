"""The SDK bootstrap must re-read .pth files in the installing interpreter.

A setuptools editable install writes ``__editable__*.pth``. Those files are
processed at interpreter startup. ``importlib.invalidate_caches()`` does not
read them, so a process that just ran ``pip install -e`` cannot import the
package until ``site.addsitedir()`` runs. The GitHub Actions failure of
31 August 2026 was that path.

These tests assert the mechanism, not that ``ai_asset_hub`` is already installed
in the test interpreter. A happy-path import would go green on a developer
machine and miss the CI-only install branch.
"""
from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path

import pytest

from tests.repository_root import SKIP_NO_REPOSITORY_ROOT, find_repository_root

ROOT = find_repository_root(Path(__file__).resolve().parent)
harness = None
if ROOT is not None:
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        import run_functional_test_cases as harness  # noqa: E402
    except ImportError:
        harness = None


def _require_harness():
    if ROOT is None or harness is None:
        pytest.skip(SKIP_NO_REPOSITORY_ROOT)


def test_invalidate_caches_does_not_honour_new_pth_files(
    tmp_path, monkeypatch
) -> None:
    """Fresh .pth files are invisible until site.addsitedir runs."""
    _require_harness()
    site_dir = tmp_path / "site"
    pkg_root = tmp_path / "src"
    pkg = pkg_root / "sdk_pth_probe"
    site_dir.mkdir()
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("PROBE = 'from-pth'\n")
    (site_dir / "sdk_pth_probe.pth").write_text(str(pkg_root) + "\n")

    monkeypatch.delitem(sys.modules, "sdk_pth_probe", raising=False)
    importlib.invalidate_caches()
    try:
        importlib.import_module("sdk_pth_probe")
        raise AssertionError("invalidate_caches must not load a newly written .pth")
    except ModuleNotFoundError:
        pass

    monkeypatch.setattr(harness, "_distribution_site_dirs", lambda: [str(site_dir)])
    harness._reread_site_after_install()
    importlib.invalidate_caches()
    mod = importlib.import_module("sdk_pth_probe")
    assert mod.PROBE == "from-pth"
    monkeypatch.delitem(sys.modules, "sdk_pth_probe", raising=False)


def test_ensure_sdk_installed_rereads_site_after_pip_install() -> None:
    """The install branch must call _reread_site_after_install before import.

    Catches a regression that restores invalidate_caches-only. Does not catch a
    wrong directory list if addsitedir is still invoked, and does not run pip.
    """
    _require_harness()
    source = inspect.getsource(harness._ensure_sdk_installed)
    after_pip = source.split('"-e"', maxsplit=1)[1]
    assert "_reread_site_after_install()" in after_pip
    reread_at = after_pip.index("_reread_site_after_install()")
    import_at = after_pip.index('import_module("ai_asset_hub")')
    assert reread_at < import_at
    assert 'FATAL: SDK installed but not importable' in after_pip
    assert "test.skip" not in after_pip.lower()
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert "pip install -e sdk/python" not in workflow
