"""Fail when Settings (or fixed ad-hoc) env vars are missing from .env.example files.

The example files are the contract between the code and local
provisioning. A variable read in code but absent from the example is drift.
``.env`` itself stays untracked — this test never opens it for values.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.core.config import Settings

# Fixed names read outside Settings (backend/app/). Dynamic names from DB
# (credential_env_var, bind_password_env_var) are not enumerable here.
ADHOC_APP_ENV_VARS = frozenset(
    {
        "AZURE_BLOB_ENDPOINT",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_SERVICE_NAME",
    }
)

_KEY_RE = re.compile(r"^\s*#?\s*([A-Z][A-Z0-9_]*)=", re.MULTILINE)

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_EXAMPLE = REPO_ROOT / "backend" / ".env.example"
ROOT_EXAMPLE = REPO_ROOT / ".env.example"


def _settings_env_names() -> frozenset[str]:
    return frozenset(name.upper() for name in Settings.model_fields)


def _required_env_names() -> frozenset[str]:
    return _settings_env_names() | ADHOC_APP_ENV_VARS


def _documented_keys(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return set(_KEY_RE.findall(text))


@pytest.mark.parametrize(
    "example_path",
    [BACKEND_EXAMPLE, ROOT_EXAMPLE],
    ids=["backend/.env.example", ".env.example"],
)
def test_env_example_documents_every_settings_and_adhoc_var(example_path: Path) -> None:
    assert example_path.is_file(), f"missing example file: {example_path}"
    documented = _documented_keys(example_path)
    missing = sorted(_required_env_names() - documented)
    assert not missing, (
        f"{example_path.relative_to(REPO_ROOT)} is missing env vars the app reads:\n"
        + "\n".join(f"  - {k}" for k in missing)
    )


def test_required_env_inventory_is_non_empty() -> None:
    names = _required_env_names()
    assert "DATABASE_URL" in names
    assert "SECRET_KEY" in names
    assert "AZURE_BLOB_ENDPOINT" in names
    assert len(names) >= 100
