#!/usr/bin/env python3
"""Fail when the unit suite collects fewer tests than the recorded floor.

A silently shrinking suite is the same defect class as a gate that cannot fail.
The floor is the collected count after ``-m "not load and not integration"``.
Measured 4 September 2026 on this repository: 418 tests selected after that
marker filter (422 collected, four load or integration tests deselected).
The script-file reference gate raised the previous floor of 417 to 418.
A count floor is exact by design, not a margin like the coverage ratchets.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
UNIT_COLLECTED_FLOOR = 418
_COLLECTED_RE = re.compile(
    r"^(\d+)/\d+ tests collected",
    re.MULTILINE,
)


def collect_unit_count() -> int:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/unit",
            "-m",
            "not load and not integration",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        cwd=BACKEND,
        check=False,
        capture_output=True,
        text=True,
    )
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        # A collected-count line can still accompany import failures. Preserve
        # both streams so CI reports every collection error and traceback.
        raise SystemExit(
            f"assert_pytest_unit_count: pytest collection exited {proc.returncode}\n"
            "--- pytest stdout ---\n"
            f"{proc.stdout or ''}\n"
            "--- pytest stderr ---\n"
            f"{proc.stderr or ''}"
        )
    match = _COLLECTED_RE.search(text)
    if match is None:
        raise SystemExit(
            "assert_pytest_unit_count: could not parse collected count from\n"
            f"{text[-2000:]}"
        )
    return int(match.group(1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--floor",
        type=int,
        default=UNIT_COLLECTED_FLOOR,
        help="Minimum collected unit tests after marker filter",
    )
    args = ap.parse_args()
    collected = collect_unit_count()
    print(
        f"Unit suite collected {collected} tests "
        f"(floor {args.floor}; marker filter deselects load/integration)"
    )
    if collected < args.floor:
        print(
            f"ERROR: unit suite shrank: collected {collected} < floor {args.floor}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
