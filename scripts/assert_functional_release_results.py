#!/usr/bin/env python3
"""Assert complete, all-Pass merged functional release evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import load_workbook


def _catalogue(path: Path) -> dict[str, str]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook["Test_Cases"]
    cases = {
        str(sheet.cell(row, 1).value): str(sheet.cell(row, 5).value)
        for row in range(2, sheet.max_row + 1)
        if sheet.cell(row, 1).value
    }
    workbook.close()
    return cases


def assert_release_results(
    results: dict[str, list[str]],
    catalogue: dict[str, str],
    component_statuses: dict[str, int] | None = None,
    profile: str = "composed",
) -> None:
    catalogue_ids = set(catalogue)
    missing = sorted(catalogue_ids - set(results))
    extra = sorted(set(results) - catalogue_ids)
    if missing or extra:
        raise AssertionError(
            "merged result keys differ from catalogue: "
            f"missing={missing[:20]} extra={extra[:20]}"
        )

    expected = {
        case_id: (
            "Not Applicable"
            if profile == "community" and edition.strip().lower() == "enterprise"
            else "Pass"
        )
        for case_id, edition in catalogue.items()
    }
    unexpected = sorted(
        (case_id, value[0], expected[case_id], value[1][:160])
        for case_id, value in results.items()
        if value[0] != expected[case_id]
    )
    if unexpected:
        details = "; ".join(
            f"{case_id}={status}, expected {wanted} ({note})"
            for case_id, status, wanted, note in unexpected[:40]
        )
        raise AssertionError(
            f"{profile} harness has {len(unexpected)} unexpected result(s): {details}"
        )

    failed_components = {
        label: status
        for label, status in (component_statuses or {}).items()
        if status != 0
    }
    if failed_components:
        details = "; ".join(
            f"{label}=exit {status}"
            for label, status in failed_components.items()
        )
        raise AssertionError(f"component process failure(s): {details}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument(
        "--catalogue",
        type=Path,
        default=Path("docs/qa/AI_Asset_Hub_Functional_Test_Cases.xlsx"),
    )
    parser.add_argument(
        "--component-status",
        action="append",
        default=[],
        metavar="LABEL=CODE",
    )
    parser.add_argument(
        "--profile",
        choices=("community", "composed"),
        default="composed",
        help="Expected result profile: Enterprise cases are Not Applicable in Community",
    )
    args = parser.parse_args()

    statuses: dict[str, int] = {}
    for raw in args.component_status:
        label, separator, code = raw.rpartition("=")
        if not separator or not label:
            raise SystemExit(f"invalid --component-status {raw!r}; use LABEL=CODE")
        statuses[label] = int(code)

    results = json.loads(args.results.read_text())
    catalogue = _catalogue(args.catalogue)
    try:
        assert_release_results(results, catalogue, statuses, args.profile)
    except AssertionError as exc:
        print(f"ERROR: {exc}")
        return 1
    counts: dict[str, int] = {}
    for status, _note in results.values():
        counts[status] = counts.get(status, 0) + 1
    print(
        f"OK: {args.profile} harness {len(results)}/{len(catalogue)} complete; "
        + ", ".join(f"{status}={count}" for status, count in sorted(counts.items()))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
