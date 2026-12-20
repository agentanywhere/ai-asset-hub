#!/usr/bin/env python3
"""Report status disagreements between two functional harness JSON result files.

Used after a normal pass and a --shuffle-seed pass against the same stack.
Ignores Actual Result text; compares status only.

The mismatch count is not a stable measurement. Four passes on 31 July 2026 over
identical code, with no harness changes between them, produced 19 and then 37
mismatches, while raw failure counts moved 10 → 50 (community) and 10 / 28 / 21 /
37 (enterprise). A gate on a metric with that spread fails randomly, which is
worse than no gate because it teaches everyone to ignore red.

Any status disagreement is a failed assertion. CONTRIBUTING.md records the
Community determinism gate that consumes this comparison.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_json")
    p.add_argument("shuffled_json")
    args = p.parse_args()
    a = json.loads(Path(args.baseline_json).read_text())
    b = json.loads(Path(args.shuffled_json).read_text())
    keys = sorted(set(a) | set(b))
    mismatches: list[str] = []
    for k in keys:
        sa = (a.get(k) or ["Not Run", ""])[0]
        sb = (b.get(k) or ["Not Run", ""])[0]
        if sa != sb:
            mismatches.append(f"{k}: baseline={sa} shuffled={sb}")

    banner = "ORDER DEPENDENCE"
    print(f"{banner}: {len(mismatches)} mismatches across {len(keys)} cases")
    for line in mismatches:
        print(f"{banner}:   {line}")
    if not mismatches:
        print(f"{banner}: no disagreements in this pair")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
