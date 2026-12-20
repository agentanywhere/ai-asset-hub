#!/usr/bin/env python3
"""Hard-fail when Automation=P catalogue claims do not resolve to a real Playwright test.

Renaming a Playwright leaf title unbinds ``frontend/e2e/<file>::<title>`` claims.
Coverage then becomes Not Run while the pipeline stays green. This guard fails the
process and prints every offending claim string.

Modes:
  --source   (default) every UI_PLAYWRIGHT_CLAIMS title must appear as test('…') /
             test(\"…\") in the claimed spec file.
  --junit X  every claim must also resolve in the ingested Playwright JUnit map.

Exit 0 when all claims resolve; exit 1 with the offending claim strings printed.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from ui_playwright_claims import UI_PLAYWRIGHT_CLAIMS, claim_trace  # noqa: E402

# Playwright titles used in this repo are single-quoted or double-quoted string literals.
_TEST_TITLE_RE = re.compile(
    r"""(?:^|\n)\s*(?:test|it)\s*\(\s*(['"])(.*?)\1""",
    re.MULTILINE,
)


def titles_in_spec(spec_rel: str) -> set[str]:
    path = ROOT / spec_rel
    if not path.is_file():
        return set()
    text = path.read_text(encoding="utf-8")
    return {m.group(2) for m in _TEST_TITLE_RE.finditer(text)}


def check_source_claims() -> list[str]:
    offenders: list[str] = []
    cache: dict[str, set[str]] = {}
    for tid, (spec, title) in sorted(UI_PLAYWRIGHT_CLAIMS.items()):
        if spec not in cache:
            cache[spec] = titles_in_spec(spec)
        titles = cache[spec]
        claim = claim_trace(tid)
        if not (ROOT / spec).is_file():
            offenders.append(f"{tid}: missing spec file for claim {claim}")
            continue
        if title not in titles:
            offenders.append(
                f"{tid}: claim does not resolve to a Playwright test title: {claim}"
            )
    return offenders


def check_junit_claims(junit_path: Path) -> list[str]:
    from ingest_playwright_results import ingest_playwright_junit, lookup

    if not junit_path.is_file():
        return [
            f"Playwright JUnit absent at {junit_path}; "
            "every Automation=P claim is unresolvable"
        ]

    outcomes = ingest_playwright_junit(junit_path)
    offenders: list[str] = []
    for test_name, outcome in sorted(outcomes.items()):
        if outcome.status in ("failed", "error"):
            offenders.append(
                f"Playwright testcase failed, claimed or unclaimed: {test_name}: "
                f"{outcome.message[:200]}"
            )
    for tid in sorted(UI_PLAYWRIGHT_CLAIMS):
        claim = claim_trace(tid)
        outcome = lookup(outcomes, claim)
        if outcome is None:
            offenders.append(
                f"{tid}: claim does not resolve in Playwright JUnit: {claim}"
            )
        elif outcome.status == "skipped" and not outcome.message.strip():
            offenders.append(
                f"{tid}: Playwright skipped without a named external dependency: "
                f"{claim}"
            )
    return offenders


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--junit",
        type=Path,
        default=None,
        help="Optional Playwright junit.xml; claims must resolve there too",
    )
    ap.add_argument(
        "--skip-source",
        action="store_true",
        help="Skip the source-title check (JUnit-only mode)",
    )
    ap.add_argument(
        "--process-exit",
        type=int,
        default=0,
        help="Playwright process exit code; any non-zero value is fatal",
    )
    ap.add_argument(
        "--run-label",
        default="Playwright",
        help="Label used when reporting a non-zero Playwright process exit",
    )
    args = ap.parse_args()

    offenders: list[str] = []
    if not args.skip_source:
        offenders.extend(check_source_claims())
    if args.junit is not None:
        offenders.extend(check_junit_claims(args.junit))
    if args.process_exit != 0:
        offenders.append(
            f"{args.run_label} process exited {args.process_exit}; "
            "an unclaimed Playwright failure cannot be discarded"
        )

    if offenders:
        print("ERROR: unresolvable Playwright catalogue claims:", file=sys.stderr)
        for line in offenders:
            print(f"  {line}", file=sys.stderr)
        print(
            f"{len(offenders)} unresolvable claim(s). "
            "Restore the leaf test title or update scripts/ui_playwright_claims.py.",
            file=sys.stderr,
        )
        return 1

    print(
        f"OK: {len(UI_PLAYWRIGHT_CLAIMS)} Automation=P claims resolve"
        + (" in source" if not args.skip_source else "")
        + (f" and in {args.junit}" if args.junit else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
