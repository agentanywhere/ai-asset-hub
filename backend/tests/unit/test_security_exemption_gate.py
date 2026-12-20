"""Unit tests for strict npm/Trivy exemption validation."""
import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "check_security_exemptions", ROOT / "scripts" / "check_security_exemptions.py"
)
assert SPEC and SPEC.loader
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def _future() -> str:
    return (date.today() + timedelta(days=30)).isoformat()


def test_exemption_reason_is_mandatory(tmp_path):
    path = tmp_path / "exemptions.txt"
    path.write_text(f"GHSA-aaaa-bbbb-cccc | {_future()} | \n")
    with pytest.raises(ValueError, match="empty reason"):
        gate.load_exemptions(path)


def test_duplicate_exemption_is_fatal(tmp_path):
    path = tmp_path / "exemptions.txt"
    line = f"GHSA-aaaa-bbbb-cccc | {_future()} | accepted temporarily\n"
    path.write_text(line + line)
    with pytest.raises(ValueError, match="duplicate"):
        gate.load_exemptions(path)


def test_unexempted_fails_but_stale_feed_exemption_warns(capsys):
    exemptions = {"CVE-2026-1234": (date.today(), "temporary")}
    errors = gate.check({"CVE-2026-9999"}, exemptions, scanner="trivy")
    assert errors == [
        "unexempted HIGH/CRITICAL advisory: CVE-2026-9999",
    ]
    assert (
        "stale exemption, set=trivy, advisory no longer reported: CVE-2026-1234"
        in capsys.readouterr().err
    )
def test_npm_and_trivy_extract_high_and_critical_ids_only():
    npm = {
        "vulnerabilities": {
            "pkg": {
                "via": [
                    {
                        "severity": "high",
                        "url": "https://github.com/advisories/GHSA-aaaa-bbbb-cccc",
                    },
                    {
                        "severity": "moderate",
                        "url": "https://github.com/advisories/GHSA-dddd-eeee-ffff",
                    },
                ]
            }
        }
    }
    trivy = {
        "Results": [
            {
                "Vulnerabilities": [
                    {"Severity": "CRITICAL", "VulnerabilityID": "CVE-2026-1234"},
                    {"Severity": "LOW", "VulnerabilityID": "CVE-2026-5678"},
                ]
            }
        ]
    }
    assert gate.npm_findings([npm]) == {"GHSA-AAAA-BBBB-CCCC"}
    assert gate.trivy_findings([trivy]) == {"CVE-2026-1234"}
    assert gate.npm_findings([npm], severity="critical") == set()
    assert gate.trivy_findings([trivy], severity="critical") == {"CVE-2026-1234"}


def test_critical_threshold_ignores_high_npm():
    npm = {
        "vulnerabilities": {
            "pkg": {
                "via": [
                    {
                        "severity": "high",
                        "url": "https://github.com/advisories/GHSA-aaaa-bbbb-cccc",
                    },
                    {
                        "severity": "critical",
                        "url": "https://github.com/advisories/GHSA-zzzz-yyyy-xxxx",
                    },
                ]
            }
        }
    }
    assert gate.npm_findings([npm], severity="critical") == {"GHSA-ZZZZ-YYYY-XXXX"}


def test_pip_findings_require_recorded_severity():
    report = {
        "dependencies": [
            {
                "name": "demo",
                "vulns": [
                    {"id": "CVE-2026-1111", "severity": "critical"},
                    {"id": "CVE-2026-2222", "severity": "high"},
                    {"id": "CVE-2026-3333"},
                ],
            }
        ]
    }
    assert gate.pip_findings([report], severity="critical") == {"CVE-2026-1111"}
    assert gate.pip_findings([report], severity="high") == {
        "CVE-2026-1111",
        "CVE-2026-2222",
    }
