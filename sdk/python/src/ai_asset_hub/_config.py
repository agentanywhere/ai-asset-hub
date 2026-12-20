"""Profile loader for ~/.ahub/config.toml.

Config file format::

    [default]
    base_url = "http://localhost:9001"
    api_key  = "ahub_..."

    [production]
    base_url = "https://hub.example.com"
    api_key  = "ahub_prod_..."

The special section name ``default`` is used when ``--profile`` is omitted.
Environment variables ``AHUB_BASE_URL`` and ``AHUB_API_KEY`` always take
precedence over the config file.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:
    try:
        import tomli as tomllib  # type: ignore[no-redef]
    except ModuleNotFoundError:
        tomllib = None  # type: ignore[assignment]

_CONFIG_PATH = Path.home() / ".ahub" / "config.toml"


def load_profile(profile: str = "default") -> dict[str, Any]:
    """Return config values for *profile* from ``~/.ahub/config.toml``.

    Returns an empty dict when the file does not exist or cannot be parsed.
    """
    if tomllib is None or not _CONFIG_PATH.exists():
        return {}
    try:
        with _CONFIG_PATH.open("rb") as fh:
            data = tomllib.load(fh)
        return dict(data.get(profile, data.get("default", {})))
    except Exception:
        return {}


def resolve_client_args(
    profile: str = "default",
    base_url: str | None = None,
    api_key: str | None = None,
) -> tuple[str, str | None]:
    """Return ``(base_url, api_key)`` with env vars and profile defaults applied.

    Priority (highest first): explicit argument, environment variable, profile
    from config file, built-in default.
    """
    cfg = load_profile(profile)
    resolved_base = (
        base_url
        or os.environ.get("AHUB_BASE_URL")
        or cfg.get("base_url")
        or "http://localhost:9001"
    )
    resolved_key = (
        api_key
        or os.environ.get("AHUB_API_KEY")
        or cfg.get("api_key")
    )
    return resolved_base, resolved_key
