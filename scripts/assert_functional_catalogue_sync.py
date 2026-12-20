#!/usr/bin/env python3
"""Fail when the functional generator and canonical catalogue disagree."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from generate_functional_test_cases_xlsx import build_rows


ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "docs" / "qa" / "AI_Asset_Hub_Functional_Test_Cases.xlsx"


def assert_catalogue_sync(
    generated_ids: list[str],
    catalogue_ids: list[str],
) -> None:
    generated_counts = Counter(generated_ids)
    catalogue_counts = Counter(catalogue_ids)
    generated_duplicates = sorted(
        tc_id for tc_id, count in generated_counts.items() if count > 1
    )
    catalogue_duplicates = sorted(
        tc_id for tc_id, count in catalogue_counts.items() if count > 1
    )
    missing_from_catalogue = sorted(set(generated_ids) - set(catalogue_ids))
    missing_from_generator = sorted(set(catalogue_ids) - set(generated_ids))

    errors: list[str] = []
    if generated_duplicates:
        errors.append(f"generator duplicates: {generated_duplicates}")
    if catalogue_duplicates:
        errors.append(f"catalogue duplicates: {catalogue_duplicates}")
    if missing_from_catalogue:
        errors.append(
            "generated but absent from catalogue: "
            f"{missing_from_catalogue}"
        )
    if missing_from_generator:
        errors.append(
            "catalogue but absent from generator: "
            f"{missing_from_generator}"
        )
    if errors:
        raise AssertionError("Functional catalogue drift: " + "; ".join(errors))


def _catalogue_ids() -> list[str]:
    workbook = load_workbook(CATALOGUE, read_only=True, data_only=True)
    sheet = workbook["Test_Cases"]
    ids = [
        str(sheet.cell(row, 1).value)
        for row in range(2, sheet.max_row + 1)
        if sheet.cell(row, 1).value
    ]
    workbook.close()
    return ids


def main() -> int:
    generated_ids = [str(row[0]) for row in build_rows()]
    catalogue_ids = _catalogue_ids()
    assert_catalogue_sync(generated_ids, catalogue_ids)
    print(
        "Functional catalogue sync: "
        f"{len(generated_ids)} generated = {len(catalogue_ids)} canonical"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
