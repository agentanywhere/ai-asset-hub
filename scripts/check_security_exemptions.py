#!/usr/bin/env python3
"""Gate npm-audit, pip-audit or Trivy JSON against explicit, expiring exemptions."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

SEVERITY_SETS = {
    "high": frozenset({"high", "critical"}),
    "critical": frozenset({"critical"}),
}
IDENTIFIER = re.compile(r"^(?:GHSA-[a-z0-9-]+|CVE-\d{4}-\d+|PYSEC-\d{4}-\d+|[A-Z][A-Z0-9._-]+-\d+)$")

# Staleness follows the source of a finding. Third-party vulnerability feeds
# can remove advisories after remediation or change their output over time, so
# stale rows warn instead of making a successful fix fail CI. Any future set
# must choose its policy explicitly; an unknown name is a hard error.
STALE_POLICY: dict[str, bool] = {
    "npm": False,
    "pip": False,
    "trivy": False,
}


def stale_fatal_for(scanner: str) -> bool:
    try:
        return STALE_POLICY[scanner]
    except KeyError as exc:
        raise ValueError(
            f"unknown exemption set {scanner!r}; add it to STALE_POLICY with "
            "True (FATAL: findings from this repository) or False (WARN: "
            "findings from a third-party vulnerability feed)"
        ) from exc


def load_exemptions(path: Path) -> dict[str, tuple[date, str]]:
    exemptions: dict[str, tuple[date, str]] = {}
    for line_number, raw in enumerate(path.read_text().splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 3:
            raise ValueError(
                f"{path}:{line_number}: expected 'ID | YYYY-MM-DD | reason'"
            )
        identifier, expires_raw, reason = parts
        if not IDENTIFIER.fullmatch(identifier):
            raise ValueError(f"{path}:{line_number}: malformed advisory ID {identifier!r}")
        identifier = identifier.upper()
        if identifier in exemptions:
            raise ValueError(f"{path}:{line_number}: duplicate exemption {identifier}")
        if not reason:
            raise ValueError(f"{path}:{line_number}: exemption {identifier} has empty reason")
        try:
            expires = date.fromisoformat(expires_raw)
        except ValueError as exc:
            raise ValueError(
                f"{path}:{line_number}: invalid expiry date {expires_raw!r}"
            ) from exc
        if expires < date.today():
            raise ValueError(
                f"{path}:{line_number}: exemption {identifier} expired on {expires}"
            )
        exemptions[identifier] = (expires, reason)
    return exemptions


def _severities(threshold: str) -> frozenset[str]:
    try:
        return SEVERITY_SETS[threshold]
    except KeyError as exc:
        raise ValueError(f"unknown severity threshold {threshold!r}") from exc


def _unexempted_label(severity: str) -> str:
    return "CRITICAL" if severity == "critical" else "HIGH/CRITICAL"


def _advisory_id(via: dict[str, Any]) -> str | None:
    url = str(via.get("url", ""))
    match = re.search(r"/advisories/(GHSA-[a-z0-9-]+)", url, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    source = via.get("source")
    return str(source) if isinstance(source, str) and IDENTIFIER.fullmatch(source) else None


def npm_findings(reports: list[dict[str, Any]], *, severity: str = "high") -> set[str]:
    wanted = _severities(severity)
    findings: set[str] = set()
    for report in reports:
        vulnerabilities = report.get("vulnerabilities")
        if not isinstance(vulnerabilities, dict):
            raise ValueError("npm audit report has no vulnerabilities object")
        for vulnerability in vulnerabilities.values():
            if not isinstance(vulnerability, dict):
                continue
            for via in vulnerability.get("via", []):
                if not isinstance(via, dict):
                    continue
                if str(via.get("severity", "")).lower() not in wanted:
                    continue
                identifier = _advisory_id(via)
                if identifier is None:
                    raise ValueError(f"npm advisory has no stable identifier: {via!r}")
                findings.add(identifier)
    return findings


def trivy_findings(reports: list[dict[str, Any]], *, severity: str = "high") -> set[str]:
    wanted = _severities(severity)
    findings: set[str] = set()
    for report in reports:
        results = report.get("Results")
        if not isinstance(results, list):
            raise ValueError("Trivy report has no Results array")
        for result in results:
            if not isinstance(result, dict):
                continue
            for vulnerability in result.get("Vulnerabilities") or []:
                if str(vulnerability.get("Severity", "")).lower() not in wanted:
                    continue
                identifier = str(vulnerability.get("VulnerabilityID", ""))
                if not IDENTIFIER.fullmatch(identifier):
                    raise ValueError(f"Trivy finding has malformed ID {identifier!r}")
                findings.add(identifier.upper())
    return findings


def _pip_dependencies(report: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    if isinstance(report, list):
        return [item for item in report if isinstance(item, dict)]
    if isinstance(report, dict):
        dependencies = report.get("dependencies")
        if isinstance(dependencies, list):
            return [item for item in dependencies if isinstance(item, dict)]
    raise ValueError("pip-audit report has no dependencies list")


def pip_findings(reports: list[Any], *, severity: str = "high") -> set[str]:
    """Include only vulns whose JSON records a severity in the requested set.

    pip-audit OSV records often omit severity; those stay informational.
    """
    wanted = _severities(severity)
    findings: set[str] = set()
    for report in reports:
        for dependency in _pip_dependencies(report):
            for vuln in dependency.get("vulns") or []:
                if not isinstance(vuln, dict):
                    continue
                if str(vuln.get("severity") or vuln.get("Severity") or "").lower() not in wanted:
                    continue
                identifier = str(vuln.get("id") or "")
                if not IDENTIFIER.fullmatch(identifier):
                    raise ValueError(f"pip-audit finding has malformed ID {identifier!r}")
                findings.add(identifier.upper())
    return findings


def check(
    findings: set[str],
    exemptions: dict[str, tuple[date, str]],
    *,
    scanner: str,
    severity: str = "high",
) -> list[str]:
    exempted = set(exemptions)
    label = _unexempted_label(severity)
    errors = [
        f"unexempted {label} advisory: {item}"
        for item in sorted(findings - exempted)
    ]
    stale = [
        f"stale exemption, set={scanner}, advisory no longer reported: {item}"
        for item in sorted(exempted - findings)
    ]
    if stale_fatal_for(scanner):
        errors.extend(stale)
    elif stale:
        print(
            f"WARNING: {scanner} exemption list has stale identifiers:",
            file=sys.stderr,
        )
        for line in stale:
            print(f"  {line}", file=sys.stderr)
    return errors


_SCANNERS = {
    "npm": npm_findings,
    "trivy": trivy_findings,
    "pip": pip_findings,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "scanner",
        help=(
            "exemption set name; must exist in STALE_POLICY. "
            f"Implemented extractors: {', '.join(sorted(_SCANNERS))}"
        ),
    )
    parser.add_argument("--report", type=Path, action="append", required=True)
    parser.add_argument("--exemptions", type=Path, required=True)
    parser.add_argument(
        "--severity",
        choices=tuple(SEVERITY_SETS),
        default="high",
        help="high = HIGH+CRITICAL (default npm/Trivy gate); critical = CRITICAL only",
    )
    args = parser.parse_args()
    try:
        stale_fatal_for(args.scanner)
        extractor = _SCANNERS.get(args.scanner)
        if extractor is None:
            raise ValueError(
                f"exemption set {args.scanner!r} is in STALE_POLICY but has no "
                f"findings extractor; implemented: {sorted(_SCANNERS)}"
            )
        exemptions = load_exemptions(args.exemptions)
        reports = [json.loads(path.read_text()) for path in args.report]
        findings = extractor(reports, severity=args.severity)
        errors = check(
            findings,
            exemptions,
            scanner=args.scanner,
            severity=args.severity,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"security exemption gate: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(
        f"security exemption gate: {len(findings)} finding(s), "
        f"{len(exemptions)} current exemption(s)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
