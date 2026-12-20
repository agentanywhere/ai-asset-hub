"""Output formatters for the ahub CLI.

Supported formats: ``json``, ``table``, ``yaml``.  YAML requires PyYAML; if it
is not installed the formatter falls back to JSON and prints a warning.
"""
from __future__ import annotations

import io
import json
import sys
from typing import Any

_YAML_AVAILABLE = True
try:
    import yaml  # type: ignore[import-untyped]
except ImportError:
    _YAML_AVAILABLE = False


def _flatten(obj: Any) -> Any:
    """Recursively convert objects to JSON-serialisable types."""
    if isinstance(obj, dict):
        return {k: _flatten(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_flatten(i) for i in obj]
    return obj


def _unwrap_page(data: Any) -> Any:
    """If *data* looks like a Page envelope, return the items list for table/yaml rendering."""
    if isinstance(data, dict) and "items" in data and "total" in data:
        return data["items"]
    return data


def render(data: Any, fmt: str = "table", *, file: "io.TextIOBase | None" = None) -> None:
    """Print *data* to *file* (defaults to stdout) in the requested *fmt*.

    *data* may be a single dict, a list of dicts, or a raw value.
    For ``table`` and ``yaml`` output, page envelopes are unwrapped so that
    only the items list is rendered.  JSON output always includes the full
    envelope so scripts can read ``total`` and pagination offsets.
    """
    out = file or sys.stdout
    fmt = (fmt or "table").lower()

    if fmt == "json":
        print(json.dumps(_flatten(data), indent=2, default=str), file=out)
        return

    # Unwrap page envelopes for human-readable formats
    display_data = _unwrap_page(data)

    if fmt == "yaml":
        if not _YAML_AVAILABLE:
            print(
                "Warning: PyYAML not installed; falling back to JSON. "
                "Install with: pip install pyyaml",
                file=sys.stderr,
            )
            print(json.dumps(_flatten(display_data), indent=2, default=str), file=out)
            return
        print(yaml.dump(_flatten(display_data), default_flow_style=False, allow_unicode=True), file=out, end="")
        return

    # table (default)
    _render_table(display_data, out)


def _render_table(data: Any, out: "io.TextIOBase") -> None:
    rows: list[dict]
    if isinstance(data, list):
        rows = [r if isinstance(r, dict) else {"value": r} for r in data]
    elif isinstance(data, dict):
        rows = [data]
    else:
        print(str(data), file=out)
        return

    if not rows:
        print("(no results)", file=out)
        return

    # Collect columns (first row drives header order)
    all_keys: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for k in row:
            if k not in seen:
                seen.add(k)
                all_keys.append(k)

    # Prefer a sensible default column order for common patterns
    _PREFERRED = ["id", "name", "owner", "status", "version", "approval_status", "tags", "created_at"]
    sorted_keys = [k for k in _PREFERRED if k in seen] + [k for k in all_keys if k not in _PREFERRED]

    # Compute column widths
    widths = {k: max(len(k), max(len(_cell(r.get(k))) for r in rows)) for k in sorted_keys}

    sep = "  "
    header = sep.join(k.upper().ljust(widths[k]) for k in sorted_keys)
    divider = sep.join("-" * widths[k] for k in sorted_keys)
    print(header, file=out)
    print(divider, file=out)
    for row in rows:
        line = sep.join(_cell(row.get(k)).ljust(widths[k]) for k in sorted_keys)
        print(line, file=out)


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        return ",".join(str(i) for i in v)
    if isinstance(v, dict):
        return json.dumps(v, separators=(",", ":"))
    return str(v)
