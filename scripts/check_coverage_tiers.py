#!/usr/bin/env python3
"""Enforce Tier A (module) and Tier B (combined ratchet) coverage gates.

Tier A floors are edition-independent: community clears every one of them.

Tier B floors ARE per edition. Under EDITION=community the enterprise-gated
handlers never execute, so their statements sit in the denominator and not the
numerator, and community cannot reach the enterprise figure. The measured
figures and the floors in force are recorded in docs/MEASURED-REPORT.md.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Community unit+integration measurement on 2026-08-28. Each (line%, branch%)
# floor is a regression ratchet, not a coverage standard, and sits one or two
# whole percentage points below the measured module result:
# startup_checks 92.76/87.88 -> 91/86 (margins 1.76/1.88);
# url_guard 98.13/95.83 -> 97/94 (margins 1.13/1.83);
# tenancy 100.00/100.00 -> 98/98 (margins 2.00/2.00);
# governance_retention 100.00/100.00 -> 98/98 (margins 2.00/2.00);
# content_service 91.53/78.57 -> 90/77 (margins 1.53/1.57);
# rate_limit 81.21/63.89 -> 80/62 (margins 1.21/1.89);
# _asset_router 81.58/72.67 -> 80/71 (margins 1.58/1.67).
TIER_A: dict[str, tuple[float, float]] = {
    "app/core/startup_checks.py": (91.0, 86.0),
    "app/core/url_guard.py": (97.0, 94.0),
    "app/core/tenancy.py": (98.0, 98.0),
    "app/core/governance_retention.py": (98.0, 98.0),
    "app/core/content_service.py": (90.0, 77.0),
    "app/core/rate_limit.py": (80.0, 62.0),
    "app/api/_asset_router.py": (80.0, 71.0),
}

# Community unit+integration measurement with TENANT_ISOLATION_MODE=off on
# 2026-08-28: 80.37 line / 60.12 branch. Floors 79/59 leave margins 1.37/1.12.
# These floors are regression ratchets rather than coverage standards.
TIER_B_FLOORS: dict[str, tuple[int, int]] = {"community": (79, 59)}

# Community split statement coverage measured on 2026-08-28: unit 60.97,
# integration 74.87, combined 80.37. Floors 59/73/79 leave margins
# 1.97/1.87/1.37. These floors are regression ratchets, not coverage standards.
SPLIT_LINE_FLOORS: dict[str, dict[str, int]] = {
    "unit": {"community": 59},
    "integration": {"community": 73},
    "combined": {"community": 79},
}

# An unset or unrecognised EDITION must never buy a weaker gate: take the
# strictest floor on each metric rather than a default edition's pair.
STRICTEST_FLOORS = (
    max(line for line, _ in TIER_B_FLOORS.values()),
    max(branch for _, branch in TIER_B_FLOORS.values()),
)


def split_line_floor(kind: str, edition_key: str) -> int:
    table = SPLIT_LINE_FLOORS[kind]
    if edition_key in table:
        return table[edition_key]
    return max(table.values())


def _line_percent(data: dict) -> float:
    """Statement (line) coverage, never the blended lines-plus-branches figure.

    coverage.py JSON ``percent_covered`` is
    ``(covered_lines + covered_branches) / (num_statements + num_branches)``
    when branch coverage is on. The split-report ratchets were set against
    statement coverage (53.16% unit on 22 August 2026). Reading the blended
    field makes a green measurement look six points worse and fails BackendTests.
    """
    totals = data["totals"]
    if "percent_statements_covered" in totals:
        return float(totals["percent_statements_covered"])
    n = int(totals.get("num_statements") or 0)
    covered = int(totals.get("covered_lines") or 0)
    return (100.0 * covered / n) if n else 100.0


def check_split_report_floors(
    combined_path: Path,
    edition_key: str,
    failures: list[str],
) -> None:
    mapping = {
        "unit": combined_path.with_name("coverage-unit.json"),
        "integration": combined_path.with_name("coverage-integration.json"),
        "combined": combined_path,
    }
    for kind, path in mapping.items():
        floor = split_line_floor(kind, edition_key)
        if not path.is_file():
            failures.append(f"{kind} coverage report missing: {path}")
            print(f"Split {kind}: MISSING {path} (floor {floor}%)")
            continue
        pct = _line_percent(json.loads(path.read_text()))
        print(f"Split {kind} line: {pct:.2f}% (ratchet floor {floor}%)")
        if pct + 1e-9 < floor:
            failures.append(
                f"split {kind} {edition_key}: line {pct:.2f}% < ratchet floor {floor}%"
            )


def resolve_edition() -> tuple[str, tuple[int, int]]:
    """Return (label, (line_floor, branch_floor)) for the ambient EDITION."""
    raw = (os.environ.get("EDITION") or "").strip().lower()
    if raw in TIER_B_FLOORS:
        return raw, TIER_B_FLOORS[raw]
    label = f"{raw or '(unset)'} → strictest"
    return label, STRICTEST_FLOORS


def _norm(path: str) -> str:
    p = path.replace("\\", "/")
    if "/app/" in p:
        return "app/" + p.split("/app/", 1)[1]
    if p.startswith("app/"):
        return p
    return p


def main() -> int:
    edition, (line_floor, branch_floor) = resolve_edition()
    edition_key = (os.environ.get("EDITION") or "").strip().lower()

    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True, help="coverage.json path")
    ap.add_argument("--enforce", action="store_true")
    ap.add_argument(
        "--ratchet",
        type=int,
        default=line_floor,
        help="Override the Tier B line floor (default: this edition's floor)",
    )
    ap.add_argument(
        "--branch-ratchet",
        type=int,
        default=branch_floor,
        help="Override the Tier B branch floor (default: this edition's floor)",
    )
    args = ap.parse_args()

    data = json.loads(Path(args.report).read_text())
    totals = data["totals"]
    line_pct = _line_percent(data)
    bn = int(totals.get("num_branches") or 0)
    br = int(totals.get("covered_branches") or 0)
    branch_pct = (100.0 * br / bn) if bn else 100.0

    files = {_norm(k): v["summary"] for k, v in data["files"].items()}

    print(f"Tier B edition: {edition}")
    print(f"Tier B combined line: {line_pct:.2f}% (floor {args.ratchet}%)")
    print(f"Tier B combined branch: {branch_pct:.2f}% (floor {args.branch_ratchet}%)")
    print("Tier A modules:")

    failures: list[str] = []
    for mod, (line_need, branch_need) in TIER_A.items():
        summary = None
        for k, s in files.items():
            if k.endswith(mod) or k == mod:
                summary = s
                break
        if summary is None:
            failures.append(f"{mod}: missing from coverage report")
            print(f"  {mod}: MISSING")
            continue
        n = int(summary.get("num_statements") or 0)
        covered = int(summary.get("covered_lines") or 0)
        miss = n - covered
        line_only = (100.0 * covered / n) if n else 100.0
        bnum = int(summary.get("num_branches") or 0)
        bcov = int(summary.get("covered_branches") or 0)
        bp = (100.0 * bcov / bnum) if bnum else 100.0
        print(
            f"  {mod}: line {line_only:.1f}% branch {bp:.1f}% "
            f"(need {line_need:.0f}/{branch_need:.0f}; stmts={n} miss={miss})"
        )
        if line_only + 1e-9 < line_need:
            failures.append(f"{mod}: line {line_only:.1f}% < {line_need}%")
        if bp + 1e-9 < branch_need:
            failures.append(f"{mod}: branch {bp:.1f}% < {branch_need}%")

    check_split_report_floors(Path(args.report), edition_key, failures)

    if line_pct + 1e-9 < args.ratchet:
        failures.append(
            f"Tier B {edition}: combined line {line_pct:.2f}% < floor {args.ratchet}% "
            f"(branch was {branch_pct:.2f}%, floor {args.branch_ratchet}%)"
        )
    if branch_pct + 1e-9 < args.branch_ratchet:
        failures.append(
            f"Tier B {edition}: combined branch {branch_pct:.2f}% < floor "
            f"{args.branch_ratchet}% (line was {line_pct:.2f}%, floor {args.ratchet}%)"
        )

    if failures:
        print("\nCoverage gate failures:")
        for f in failures:
            print(f"  - {f}")
        if args.enforce:
            return 1
        print("(report only; pass --enforce to fail)")
        return 0
    print("\nAll Tier A / Tier B gates satisfied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
