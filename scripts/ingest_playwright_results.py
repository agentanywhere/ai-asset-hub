#!/usr/bin/env python3
"""Parse Playwright JUnit XML into a claimable outcome map.

Usage:
  python3 scripts/ingest_playwright_results.py frontend/playwright-report/junit.xml
  python3 scripts/ingest_playwright_results.py --json-out /tmp/pw.json path/to/junit.xml

Outcomes: passed | failed | skipped.
Keys are normalised as ``frontend/e2e/<file>::<test title>`` where test title is the
leaf name after the Playwright ``›`` separator (full ``Describe › title`` also indexed).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlaywrightOutcome:
    status: str  # passed | failed | skipped
    file: str  # e.g. frontend/e2e/login.spec.ts
    classname: str  # junit classname (usually bare filename)
    name: str  # full junit name (Describe › title)
    title: str  # leaf title after ›
    time_s: float
    message: str = ""


_SEP = re.compile(r"\s*[›>]\s*")


def _leaf_title(name: str) -> str:
    parts = _SEP.split(name.strip())
    return parts[-1].strip() if parts else name.strip()


def _norm_file(classname: str) -> str:
    cls = (classname or "").strip().replace("\\", "/")
    if cls.startswith("frontend/e2e/"):
        return cls
    if cls.startswith("e2e/"):
        return f"frontend/{cls}"
    # Playwright junit classname is typically the bare filename.
    base = Path(cls).name
    return f"frontend/e2e/{base}"


def ingest_playwright_junit(path: Path | str) -> dict[str, PlaywrightOutcome]:
    """Return map keyed by claim strings ``frontend/e2e/<file>::<title>``.

    Also indexes the full ``Describe › title`` form so either claim style works.
    When duplicate keys conflict, failed > skipped > passed (worst wins).
    """
    root = ET.parse(path).getroot()
    by_key: dict[str, PlaywrightOutcome] = {}

    def rank(status: str) -> int:
        return {"failed": 3, "skipped": 2, "passed": 1}.get(status, 0)

    def put(key: str, outcome: PlaywrightOutcome) -> None:
        prev = by_key.get(key)
        if prev is None or rank(outcome.status) >= rank(prev.status):
            by_key[key] = outcome

    for suite in root.iter("testsuite"):
        for case in suite.findall("testcase"):
            classname = case.get("classname") or suite.get("name") or ""
            name = case.get("name") or ""
            time_s = float(case.get("time") or 0)
            file_path = _norm_file(classname)
            title = _leaf_title(name)

            failure = case.find("failure")
            error = case.find("error")
            skipped = case.find("skipped")
            if failure is not None or error is not None:
                node = failure if failure is not None else error
                status = "failed"
                message = (node.get("message") or "") + " " + ((node.text or "").strip())
                message = message.strip()[:800]
            elif skipped is not None:
                status = "skipped"
                skip_property = next(
                    (
                        prop.get("value") or prop.text or ""
                        for prop in case.findall("./properties/property")
                        if prop.get("name") == "skip"
                    ),
                    "",
                )
                message = (
                    skipped.get("message") or skip_property or skipped.text or ""
                ).strip()[:800]
            else:
                status = "passed"
                message = ""

            outcome = PlaywrightOutcome(
                status=status,
                file=file_path,
                classname=classname,
                name=name,
                title=title,
                time_s=time_s,
                message=message,
            )
            put(f"{file_path}::{title}", outcome)
            put(f"{file_path}::{name}", outcome)

    return by_key


def lookup(
    outcomes: dict[str, PlaywrightOutcome],
    claim: str,
) -> PlaywrightOutcome | None:
    """Resolve a Traceability claim ``frontend/e2e/<spec>::<title>``."""
    claim = (claim or "").strip()
    if not claim:
        return None
    if claim in outcomes:
        return outcomes[claim]
    # Tolerate missing frontend/ prefix
    if claim.startswith("e2e/"):
        alt = f"frontend/{claim}"
        if alt in outcomes:
            return outcomes[alt]
    # Tolerate path without :: leaf vs full name already covered by dual index
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit_xml", type=Path, help="Playwright junit.xml path")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    if not args.junit_xml.is_file():
        print(f"ERROR: JUnit file not found: {args.junit_xml}", file=sys.stderr)
        return 2

    outcomes = ingest_playwright_junit(args.junit_xml)
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    # Count unique leaf claims only (file::title without full describe dupes)
    seen: set[tuple[str, str]] = set()
    for key, o in outcomes.items():
        leaf_key = (o.file, o.title)
        if leaf_key in seen:
            continue
        if key != f"{o.file}::{o.title}":
            continue
        seen.add(leaf_key)
        counts[o.status] = counts.get(o.status, 0) + 1

    print(
        f"Ingested {len(seen)} Playwright tests from {args.junit_xml}: "
        f"{counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped"
    )
    for (file, title), _ in sorted(((o.file, o.title), o) for o in outcomes.values()):
        pass  # silence
    for o in sorted({(x.file, x.title): x for x in outcomes.values()}.values(), key=lambda x: (x.file, x.title)):
        extra = f" — {o.message[:120]}" if o.message else ""
        print(f"  {o.status:7} {o.file}::" + f"{o.title}{extra}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {k: asdict(v) for k, v in outcomes.items()}
        args.json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Wrote {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
