"""Regression tests for functional-result aggregation and Playwright evidence."""
from __future__ import annotations

from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from assert_playwright_claims import check_junit_claims  # noqa: E402
from assert_functional_catalogue_sync import assert_catalogue_sync  # noqa: E402
from ingest_playwright_results import ingest_playwright_junit  # noqa: E402
from generate_functional_test_cases_xlsx import build_rows  # noqa: E402
from run_functional_test_cases import (  # noqa: E402
    _edition_exclusion_result,
    _merge_edition_results,
    _write_junit_xml,
)
from ui_playwright_claims import claim_trace  # noqa: E402


@pytest.mark.parametrize(
    ("community_status", "enterprise_status", "expected"),
    [
        ("Pass", "Pass", "Pass"),
        ("Fail", "Skipped", "Fail"),
        ("Skipped", "Fail", "Fail"),
        ("Error", "Pass", "Error"),
        ("Not Run", "Pass", "Not Run"),
        ("Blocked", "Pass", "Blocked"),
    ],
)
def test_edition_merge_preserves_the_most_severe_status(
    community_status: str,
    enterprise_status: str,
    expected: str,
) -> None:
    merged = _merge_edition_results(
        {"CASE-001": (community_status, "[pass=community] community result")},
        {"CASE-001": (enterprise_status, "[pass=enterprise] enterprise result")},
        {"CASE-001": "Both"},
    )

    status, note = merged["CASE-001"]
    assert status == expected
    assert f"community={community_status}" in note
    assert f"enterprise={enterprise_status}" in note


def test_not_applicable_plus_pass_resolves_to_pass() -> None:
    merged = _merge_edition_results(
        {"CASE-001": ("Not Applicable", "catalogue excludes Community")},
        {"CASE-001": ("Pass", "Enterprise assertion passed")},
        {"CASE-001": "Enterprise"},
    )
    assert merged["CASE-001"][0] == "Pass"


def test_not_applicable_is_rejected_when_catalogue_includes_the_edition() -> None:
    with pytest.raises(
        ValueError,
        match=(
            "CASE-001: Community cannot be Not Applicable when "
            "catalogue Edition=Both"
        ),
    ):
        _merge_edition_results(
            {"CASE-001": ("Not Applicable", "runner declined")},
            {"CASE-001": ("Pass", "asserted")},
            {"CASE-001": "Both"},
        )


def test_not_applicable_in_both_editions_is_rejected() -> None:
    with pytest.raises(
        ValueError,
        match=(
            "CASE-001: Not Applicable in both editions is forbidden "
            r"\(catalogue Edition=Enterprise\)"
        ),
    ):
        _merge_edition_results(
            {"CASE-001": ("Not Applicable", "Community excluded")},
            {"CASE-001": ("Not Applicable", "Enterprise declined")},
            {"CASE-001": "Enterprise"},
        )


@pytest.mark.parametrize("other_status", ["Skipped", "Fail"])
def test_not_applicable_cannot_hide_a_non_pass(other_status: str) -> None:
    merged = _merge_edition_results(
        {"CASE-001": ("Not Applicable", "Community excluded")},
        {"CASE-001": (other_status, "Enterprise did not pass")},
        {"CASE-001": "Enterprise"},
    )
    assert merged["CASE-001"][0] == other_status


def test_catalogue_sync_guard_rejects_drift_in_both_directions() -> None:
    with pytest.raises(
        AssertionError,
        match=(
            "generated but absent from catalogue: \\['CS-015'\\]; "
            "catalogue but absent from generator: \\['CS-014'\\]"
        ),
    ):
        assert_catalogue_sync(
            ["CS-001", "CS-015"],
            ["CS-001", "CS-014"],
        )


def test_reasonless_playwright_skip_remains_reasonless_and_fails_claim_guard(
    tmp_path: Path,
) -> None:
    junit = tmp_path / "junit.xml"
    junit.write_text(
        """\
<testsuite name="chromium">
  <testcase classname="login.spec.ts"
            name="login page shows email, password, and sign-in"
            time="0">
    <skipped />
  </testcase>
</testsuite>
""",
        encoding="utf-8",
    )

    outcome = ingest_playwright_junit(junit)[
        "frontend/e2e/login.spec.ts::login page shows email, password, and sign-in"
    ]
    assert outcome.status == "skipped"
    assert outcome.message == ""
    assert any(
        "UI-001: Playwright skipped without a named external dependency" in offender
        for offender in check_junit_claims(junit)
    )


def test_playwright_skip_property_is_preserved_as_the_dependency_reason(
    tmp_path: Path,
) -> None:
    junit = tmp_path / "junit.xml"
    junit.write_text(
        """\
<testsuite name="chromium">
  <testcase classname="login.spec.ts"
            name="login page shows email, password, and sign-in"
            time="0">
    <properties>
      <property name="skip" value="Requires external identity provider" />
    </properties>
    <skipped />
  </testcase>
</testsuite>
""",
        encoding="utf-8",
    )

    outcome = ingest_playwright_junit(junit)[
        "frontend/e2e/login.spec.ts::login page shows email, password, and sign-in"
    ]
    assert outcome.status == "skipped"
    assert outcome.message == "Requires external identity provider"
    assert not any(
        "UI-001: Playwright skipped without a named external dependency" in offender
        for offender in check_junit_claims(junit)
    )


def test_unclaimed_playwright_failure_fails_claim_guard(tmp_path: Path) -> None:
    junit = tmp_path / "junit.xml"
    junit.write_text(
        """\
<testsuite name="chromium">
  <testcase classname="safety-net.spec.ts" name="unclaimed crawler" time="0.1">
    <failure message="route crashed">route crashed</failure>
  </testcase>
</testsuite>
""",
        encoding="utf-8",
    )
    assert any(
        "Playwright testcase failed, claimed or unclaimed: "
        "frontend/e2e/safety-net.spec.ts::unclaimed crawler" in offender
        and "route crashed" in offender
        for offender in check_junit_claims(junit)
    )


def test_skipped_is_a_junit_failure_but_not_applicable_is_skipped(
    tmp_path: Path,
) -> None:
    junit = tmp_path / "functional.xml"
    _write_junit_xml(
        {
            "CASE-SKIP": ("Skipped", "dependency unavailable"),
            "CASE-NA": ("Not Applicable", "catalogue excludes Community"),
        },
        str(junit),
    )
    suite = ET.parse(junit).getroot()
    assert suite.attrib["failures"] == "1"
    assert suite.attrib["skipped"] == "1"
    cases = {case.attrib["name"]: case for case in suite.findall("testcase")}
    assert cases["CASE-SKIP"].find("failure") is not None
    assert cases["CASE-NA"].find("skipped") is not None


def test_commercial_functional_cases_are_not_scheduled_on_community() -> None:
    editions = {str(row[0]): str(row[4]) for row in build_rows() if row[0]}

    commercial_cases = {
        "DISC-005",
        "EXP-001",
        "OBS-001",
        "OBS-002",
        "UI-015",
        "UI-018",
        "UI-019",
        "UI-020",
        "UI-021",
        "UI-022",
        "UI-050",
        "UI-051",
        "UI-052",
        "UI-055",
        "UI-056",
        "UI-057",
        "UI-058",
        "UI-059",
        "UI-061",
        "UI-062",
        "UI-063",
    }
    assert {case_id: editions[case_id] for case_id in commercial_cases} == {
        case_id: "Enterprise" for case_id in commercial_cases
    }


def test_community_exclusion_retains_playwright_citation_for_every_enterprise_p_case() -> None:
    enterprise_playwright_cases = {
        str(row[0])
        for row in build_rows()
        if row[4] == "Enterprise" and row[11] == "P"
    }
    assert enterprise_playwright_cases == {
        "UI-015",
        "UI-018",
        "UI-019",
        "UI-020",
        "UI-021",
        "UI-022",
        "UI-050",
        "UI-051",
        "UI-052",
        "UI-055",
        "UI-056",
        "UI-057",
        "UI-058",
        "UI-059",
        "UI-061",
        "UI-062",
        "UI-063",
    }

    for case_id in enterprise_playwright_cases:
        status, actual = _edition_exclusion_result(
            case_id,
            "Enterprise",
            "community",
            "P",
        )
        assert status == "Not Applicable"
        assert claim_trace(case_id) in actual
