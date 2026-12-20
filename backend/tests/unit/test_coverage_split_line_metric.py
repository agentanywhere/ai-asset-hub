"""Split-report line % must be statement coverage, not coverage.py's blended total."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "check_coverage_tiers.py"

spec = importlib.util.spec_from_file_location("check_coverage_tiers", SCRIPT)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


def test_line_percent_ignores_blended_percent_covered() -> None:
    data = {
        "totals": {
            "percent_covered": 47.138888888888886,
            "percent_statements_covered": 53.15678709224834,
            "covered_lines": 6062,
            "num_statements": 11404,
            "covered_branches": 726,
            "num_branches": 2996,
        }
    }
    assert abs(mod._line_percent(data) - 53.15678709224834) < 1e-9


def test_line_percent_falls_back_to_covered_over_statements() -> None:
    data = {
        "totals": {
            "percent_covered": 10.0,
            "covered_lines": 50,
            "num_statements": 100,
        }
    }
    assert mod._line_percent(data) == 50.0
