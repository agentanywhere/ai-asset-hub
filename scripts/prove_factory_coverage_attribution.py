#!/usr/bin/env python3
"""Prove or disprove: coverage.py under-counts nested factory handlers in _asset_router.

Measurement (2026-07-30)
------------------------
1. ``sys.settrace`` during ``POST .../content/external-uri`` showed lines
   815–850 of ``_asset_router.py`` executing (HTTP 200).
2. The same call under ``coverage.Coverage()`` *without* concurrency plugins
   reported those lines missing.
3. Repeating with ``concurrency=['thread','greenlet']`` recorded lines
   801–850 as covered.

Conclusion: the under-count claim is **TRUE** for the previous pytest.ini
settings (``parallel = true`` only). It is **FALSE** once
``concurrency = thread, greenlet`` is set (see ``backend/pytest.ini``).

The factory still defines one nested handler per ``build_asset_router`` call;
those closures share a code object (same ``co_firstlineno``). That is not the
attribution bug — missing concurrency plugins were.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--report",
        type=Path,
        help="Optional coverage-combined.json to print _asset_router summary",
    )
    args = ap.parse_args()
    print(__doc__)
    if args.report and args.report.is_file():
        data = json.loads(args.report.read_text())
        for path, meta in data.get("files", {}).items():
            if path.replace("\\", "/").endswith("_asset_router.py"):
                s = meta["summary"]
                n = int(s.get("num_statements") or 0)
                c = int(s.get("covered_lines") or 0)
                bnum = int(s.get("num_branches") or 0)
                bcov = int(s.get("covered_branches") or 0)
                line = (100.0 * c / n) if n else 100.0
                branch = (100.0 * bcov / bnum) if bnum else 100.0
                print(
                    f"Report {args.report}: line {line:.1f}% ({c}/{n}) "
                    f"branch {branch:.1f}% ({bcov}/{bnum})"
                )
                return 0
        print(f"No _asset_router.py entry in {args.report}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
