#!/usr/bin/env python3
"""Validate functional-catalogue HTTP contracts against the live OpenAPI table.

Catches generator fiction of the kind that invented POST …/promote and a
``stage`` / ``version_number`` response field that the product never served.

Also enforces the Automation label invariant: an ``Automation='P'`` case must
cite one specific Playwright test (``frontend/e2e/<spec>.spec.ts::<title>``) in
its Traceability and in its recorded evidence, and an ``Automation='Y'`` case
must never be attributed to a Playwright spec. Without this guard, harness-owned
cases drift into 'P' and inherit ownership they cannot support.

Usage:
  # Against a running stack (default):
  python3 scripts/validate_catalogue_contracts.py

  # Against a saved OpenAPI document:
  python3 scripts/validate_catalogue_contracts.py --openapi /tmp/openapi.json

  # Against the FastAPI app import (CI without a live stack; needs backend deps):
  python3 scripts/validate_catalogue_contracts.py --from-app

Exit codes:
  0 — no missing routes, no unknown expected-result fields, labels consistent
  1 — one or more contract mismatches, duplicate TC_IDs, or label violations
  2 — could not load OpenAPI / workbook

Environment:
  AHUB_BASE_URL   API base (default http://localhost:9001); used unless
                  --openapi / --from-app is set.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_XLSX = ROOT / "docs" / "qa" / "AI_Asset_Hub_Functional_Test_Cases.xlsx"
BASE = os.environ.get("AHUB_BASE_URL", "http://localhost:9001")

# METHOD + absolute or root-relative API path.
# Paths may contain `{param}` placeholders — do not stop at `}`.
HTTP_RE = re.compile(
    r"\b(?P<method>GET|POST|PUT|PATCH|DELETE)\s+"
    r"(?P<path>/api/[^\s`'\"\,\;]+)",
    re.IGNORECASE,
)

# Field assertions in Expected Result — capture the left-hand identifier.
FIELD_RE = re.compile(
    r"""(?ix)
    \b(?P<field>[a-z_][a-z0-9_]*)
    \s*(?:=|==|!=|:)\s*
    (?:'[^']*'|"[^"]*"|\d+|true|false|null|none|present|set)
    |
    \b(?P<field2>[a-z_][a-z0-9_]*)\s+(?:present|set|null|absent)
    |
    \blen\s*\(\s*(?P<field3>[a-z_][a-z0-9_]*)\s*\)
    """
)

# Words that look like fields but are status / prose, not response properties.
FIELD_STOPWORDS = {
    "http",
    "status",
    "code",
    "body",
    "response",
    "request",
    "error",
    "detail",
    "message",
    "process",
    "runtimeerror",
    "element",
    "action",
    "page",
    "form",
    "button",
    "token",
    "cookie",
    "header",
    "authorization",
    "role",
    "viewer",
    "admin",
    "editor",
    "user",
    "org",
    "tenant",
    "memory",
    "size",
    "completes",
    "flat",
    "recorded",
    "visible",
    "succeeds",
    "returns",
    "creates",
    "removes",
    "loads",
    "renders",
    "persists",
    "enabled",
    "disabled",
    "forced",
    "dismissed",
    "tour",
    "reload",
    "navigate",
    "interact",
    "array",
    "list",
    "envelope",
    "items",  # Page.items is real — keep? OpenAPI Page has items. Keep allowed via schema.
    "total",
    "skip",
    "limit",
    "len",
    "ok",  # VerificationResult.ok is real
    "kid",
    "metrics",
    "true",
    "false",
    "null",
    "none",
    "present",
    "absent",
    "set",
    "and",
    "or",
    "the",
    "a",
    "an",
    "with",
    "from",
    "into",
    "for",
    "not",
    "in",
    "of",
    "to",
    "is",
    "are",
    "be",
    "by",
    "on",
    "at",
    "as",
    "no",
    "yes",
    "all",
    "both",
    "each",
    "one",
    "two",
    "second",
    "first",
    "unknown",
    "valid",
    "invalid",
    "empty",
    "missing",
    "required",
    "field",
    "fields",
    "default",
    "list",
}

# Expected Result phrases that mention collection wrappers, not leaf properties.
# Still validated when the matching response schema has them.
KNOWN_WRAPPERS = {"items", "total", "skip", "limit", "ok", "detail"}

# A Playwright citation must name ONE test: frontend/e2e/<spec>.spec.ts::<title>.
# Naming a whole spec file proves nothing about the case that cites it.
PLAYWRIGHT_CITATION_RE = re.compile(r"frontend/e2e/[\w./-]+\.spec\.ts::\s*\S")
# Any sign that a case is attributed to Playwright rather than to the harness.
PLAYWRIGHT_ATTRIB_RE = re.compile(r"(?i)\bplaywright\b|frontend/e2e/|\.spec\.ts\b")

# Documentation mounts served by FastAPI/Starlette but often absent from paths{}.
DOCS_MOUNTS = {
    ("GET", "/openapi.json"),
    ("GET", "/docs"),
    ("GET", "/redoc"),
    ("GET", "/api/docs"),
    ("GET", "/api/redoc"),
}

# Prose nouns that FIELD_RE occasionally captures from Manual expected results.
FIELD_STOPWORDS |= {"columns", "model", "models", "demo", "seed", "boot"}


def load_openapi_from_url(base: str) -> dict[str, Any]:
    import httpx

    url = urljoin(base.rstrip("/") + "/", "openapi.json")
    r = httpx.get(url, timeout=30.0)
    r.raise_for_status()
    return r.json()


def load_openapi_from_app() -> dict[str, Any]:
    backend = ROOT / "backend"
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    os.environ.setdefault("ALLOW_INSECURE_DEFAULTS", "1")
    os.environ.setdefault(
        "SECRET_KEY",
        "catalogue-contract-validator-secret-key-32",
    )
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+asyncpg://aihub:aihub@localhost:5432/aihub",
    )
    from app.main import app  # type: ignore

    return app.openapi()


def load_openapi(args: argparse.Namespace) -> dict[str, Any]:
    if args.openapi:
        return json.loads(Path(args.openapi).read_text())
    if args.from_app:
        return load_openapi_from_app()
    return load_openapi_from_url(args.base)


def norm_path(path: str) -> str:
    """Strip query/fragment and collapse path parameters to {param}."""
    path = path.strip()
    path = path.split("?", 1)[0].split("#", 1)[0]
    # Drop trailing punctuation left by prose (keep path `}`)
    while path and path[-1] in ".,;:'\")":
        path = path[:-1]
    # Explicit placeholders
    path = re.sub(r"\{[^}]+\}", "{param}", path)
    # Concrete UUIDs / uuid-like probes used in 404 cases
    path = re.sub(
        r"/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}",
        "/{param}",
        path,
    )
    path = re.sub(r"/00000000-[A-Za-z0-9_-]+", "/{param}", path)
    return path


def openapi_route_table(spec: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    """Map (METHOD, normalised_path) → operation object."""
    table: dict[tuple[str, str], dict[str, Any]] = {}
    for raw_path, methods in (spec.get("paths") or {}).items():
        np = norm_path(raw_path)
        for method, op in methods.items():
            if method.startswith("x-") or method == "parameters":
                continue
            table[(method.upper(), np)] = op if isinstance(op, dict) else {}
    return table


def resolve_ref(spec: dict[str, Any], node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if not ref:
        return node
    # #/components/schemas/Foo
    if not ref.startswith("#/"):
        return node
    cur: Any = spec
    for part in ref[2:].split("/"):
        if not isinstance(cur, dict) or part not in cur:
            return node
        cur = cur[part]
    return cur


def schema_property_names(spec: dict[str, Any], schema: Any, depth: int = 0) -> set[str]:
    """Collect property names reachable from a response schema (shallow+nested)."""
    if schema is None or depth > 6:
        return set()
    schema = resolve_ref(spec, schema)
    if not isinstance(schema, dict):
        return set()
    names: set[str] = set()
    props = schema.get("properties") or {}
    for key, sub in props.items():
        names.add(key)
        names |= schema_property_names(spec, sub, depth + 1)
    for key in ("allOf", "oneOf", "anyOf"):
        for sub in schema.get(key) or []:
            names |= schema_property_names(spec, sub, depth + 1)
    items = schema.get("items")
    if items:
        names |= schema_property_names(spec, items, depth + 1)
    additional = schema.get("additionalProperties")
    if isinstance(additional, dict):
        names |= schema_property_names(spec, additional, depth + 1)
    return names


def response_field_names(spec: dict[str, Any], op: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for code, resp in (op.get("responses") or {}).items():
        if not str(code).startswith(("2", "3")) and code != "default":
            continue
        resp = resolve_ref(spec, resp)
        if not isinstance(resp, dict):
            continue
        content = resp.get("content") or {}
        for media in content.values():
            if not isinstance(media, dict):
                continue
            names |= schema_property_names(spec, media.get("schema"))
    return names


def all_component_property_names(spec: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for schema in ((spec.get("components") or {}).get("schemas") or {}).values():
        names |= schema_property_names(spec, schema)
    return names


def extract_http_calls(trace: str, steps: str) -> list[tuple[str, str]]:
    """Return ordered unique (METHOD, raw_path) pairs from Traceability then Steps."""
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for blob in (trace or "", steps or ""):
        for m in HTTP_RE.finditer(blob):
            method = m.group("method").upper()
            path = m.group("path")
            key = (method, norm_path(path))
            if key in seen:
                continue
            seen.add(key)
            found.append((method, path))
    return found


def extract_expected_fields(expected: str) -> set[str]:
    fields: set[str] = set()
    text = expected or ""
    for m in FIELD_RE.finditer(text):
        name = m.group("field") or m.group("field2") or m.group("field3")
        if not name:
            continue
        low = name.lower()
        if low in FIELD_STOPWORDS and low not in KNOWN_WRAPPERS:
            continue
        if low.startswith("http"):
            continue
        fields.add(low)
    for m in re.finditer(r"`([a-z_][a-z0-9_]*)`", text, re.I):
        fields.add(m.group(1).lower())
    return fields


def load_cases(xlsx: Path) -> list[dict[str, str]]:
    from openpyxl import load_workbook

    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["Test_Cases"]
    headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    idx = {h: i for i, h in enumerate(headers) if h}

    def cell(row: tuple, name: str) -> str:
        i = idx.get(name)
        if i is None:
            return ""
        v = row[i] if i < len(row) else None
        return "" if v is None else str(v).strip()

    cases: list[dict[str, str]] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        tid = cell(row, "TC_ID")
        if not tid:
            continue
        cases.append(
            {
                "tc_id": tid,
                "type": cell(row, "Type"),
                "title": cell(row, "Title"),
                "steps": cell(row, "Test Steps"),
                "expected": cell(row, "Expected Result"),
                "trace": cell(row, "Traceability"),
                "automation": cell(row, "Automation"),
            }
        )
    return cases


def load_results(xlsx: Path) -> dict[str, tuple[str, str]]:
    """Map TC_ID → (Status, Actual Result) from an executed run workbook.

    Returns an empty map when the workbook carries no result columns.
    """
    from openpyxl import load_workbook

    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["Test_Cases"]
    headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    idx = {h: i for i, h in enumerate(headers) if h}
    if "Actual Result" not in idx:
        return {}
    i_id, i_status, i_actual = (
        idx["TC_ID"],
        idx.get("Status"),
        idx["Actual Result"],
    )

    def cell(row: tuple, i: int | None) -> str:
        if i is None or i >= len(row):
            return ""
        v = row[i]
        return "" if v is None else str(v).strip()

    out: dict[str, tuple[str, str]] = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        tid = cell(row, i_id)
        if tid:
            out[tid] = (cell(row, i_status), cell(row, i_actual))
    return out


def latest_results_xlsx() -> Path | None:
    dated = sorted((ROOT / "docs" / "qa").glob("AI_Asset_Hub_Functional_Test_Cases_*.xlsx"))
    return dated[-1] if dated else None


def check_automation_labels(
    cases: list[dict[str, str]],
    results: dict[str, tuple[str, str]],
) -> dict[str, list[tuple[str, str]]]:
    """Enforce the Automation label invariant. Returns violation lists by kind.

    Automation='P' means Playwright owns the case, so it must cite one specific
    test (``spec::title``) in both its Traceability and its recorded evidence.
    Automation='Y' means the harness owns it, so nothing about it may be
    attributed to a Playwright spec. Phase 10a found 23 cases breaking this:
    21 SDK cases labelled 'P' with harness evidence, and UI-074/UI-075 citing a
    spec while functional_enterprise_runners.py actually executed them.
    """
    v: dict[str, list[tuple[str, str]]] = {
        "p_trace_missing_citation": [],
        "p_result_missing_citation": [],
        "y_trace_cites_playwright": [],
        "y_result_cites_playwright": [],
        "y_in_claims_map": [],
    }

    claims: dict[str, tuple[str, str]] = {}
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from ui_playwright_claims import UI_PLAYWRIGHT_CLAIMS

        claims = UI_PLAYWRIGHT_CLAIMS
    except ImportError as exc:  # pragma: no cover - repo module is always present
        print(f"WARN: could not import ui_playwright_claims ({exc})", file=sys.stderr)

    for case in cases:
        tid = case["tc_id"]
        auto = case["automation"]
        trace = case["trace"]
        actual = results.get(tid, ("", ""))[1]

        if auto == "P":
            if not PLAYWRIGHT_CITATION_RE.search(trace):
                v["p_trace_missing_citation"].append((tid, f"Traceability={trace!r}"))
            if actual and not PLAYWRIGHT_CITATION_RE.search(actual):
                v["p_result_missing_citation"].append((tid, f"Actual={actual[:120]!r}"))
        elif auto == "Y":
            if PLAYWRIGHT_ATTRIB_RE.search(trace):
                v["y_trace_cites_playwright"].append((tid, f"Traceability={trace!r}"))
            if actual and PLAYWRIGHT_ATTRIB_RE.search(actual):
                v["y_result_cites_playwright"].append((tid, f"Actual={actual[:120]!r}"))
            if tid in claims:
                v["y_in_claims_map"].append(
                    (tid, f"UI_PLAYWRIGHT_CLAIMS[{tid!r}]={claims[tid]!r}")
                )

    return v


def prefix_of(tc_id: str) -> str:
    return tc_id.split("-", 1)[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--xlsx",
        type=Path,
        default=DEFAULT_XLSX,
        help="Catalogue workbook path",
    )
    ap.add_argument(
        "--openapi",
        type=Path,
        default=None,
        help="Path to openapi.json (skip live fetch)",
    )
    ap.add_argument(
        "--results-xlsx",
        type=Path,
        default=None,
        help=(
            "Executed run workbook used for the Automation label invariant "
            "(default: newest docs/qa/AI_Asset_Hub_Functional_Test_Cases_*.xlsx)"
        ),
    )
    ap.add_argument(
        "--no-results",
        action="store_true",
        help="Check the invariant against Traceability only, ignoring recorded evidence",
    )
    ap.add_argument(
        "--from-app",
        action="store_true",
        help="Build OpenAPI from FastAPI app import",
    )
    ap.add_argument(
        "--base",
        default=BASE,
        help="API base URL for live OpenAPI fetch",
    )
    ap.add_argument(
        "--json",
        action="store_true",
        help="Also emit machine-readable JSON summary to stdout after the report",
    )
    args = ap.parse_args()

    if not args.xlsx.exists():
        print(f"ERROR: workbook not found: {args.xlsx}", file=sys.stderr)
        return 2

    try:
        spec = load_openapi(args)
    except Exception as exc:
        print(f"ERROR: could not load OpenAPI: {exc}", file=sys.stderr)
        return 2

    routes = openapi_route_table(spec)
    backend = ROOT / "backend"
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    from app.core.commercial_routes import COMMERCIAL_ROUTE_MANIFEST

    community_stubs = {
        (method, norm_path(path)) for method, path in COMMERCIAL_ROUTE_MANIFEST
    }
    all_props = all_component_property_names(spec)
    cases = load_cases(args.xlsx)

    results_path = None if args.no_results else (args.results_xlsx or latest_results_xlsx())
    results: dict[str, tuple[str, str]] = {}
    if results_path and results_path.exists():
        results = load_results(results_path)
    automation_counts = Counter(c["automation"] or "(blank)" for c in cases)
    label_violations = check_automation_labels(cases, results)

    id_counts = Counter(c["tc_id"] for c in cases)
    duplicates = sorted([(tid, n) for tid, n in id_counts.items() if n > 1])

    docs_norm = {(m, norm_path(p)) for m, p in DOCS_MOUNTS}
    missing_routes: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    # Fiction = field name absent from every component schema (generator invention).
    fiction_fields: dict[str, list[tuple[str, str, str, set[str]]]] = defaultdict(list)
    # Schema gap = field exists on some schema but not this operation's 2xx body.
    # WARN only — may be a genuine product gap the harness should Fail.
    schema_gaps: dict[str, list[tuple[str, str, str, set[str]]]] = defaultdict(list)
    no_http: list[str] = []
    checked_http = 0
    checked_fields = 0

    def record_fields(
        tid: str,
        label: str,
        title: str,
        candidates: set[str],
        response_props: set[str] | None,
    ) -> None:
        nonlocal checked_fields
        if not candidates:
            return
        checked_fields += 1
        fiction = {
            f
            for f in candidates
            if f not in all_props and f not in FIELD_STOPWORDS and f not in KNOWN_WRAPPERS
        }
        if fiction:
            fiction_fields[prefix_of(tid)].append((tid, label, title, fiction))
        if response_props is not None:
            gap = {
                f
                for f in candidates
                if f in all_props
                and f not in response_props
                and f not in FIELD_STOPWORDS
                and f not in KNOWN_WRAPPERS
            }
            if gap:
                schema_gaps[prefix_of(tid)].append((tid, label, title, gap))

    for case in cases:
        tid = case["tc_id"]
        calls = extract_http_calls(case["trace"], case["steps"])
        expected_fields = extract_expected_fields(case["expected"])

        if not calls:
            no_http.append(tid)
            record_fields(tid, "(no HTTP route)", case["title"], expected_fields, None)
            continue

        for method, raw_path in calls:
            checked_http += 1
            key = (method, norm_path(raw_path))
            label = f"{method} {raw_path}"
            if key in docs_norm or (method, raw_path.rstrip("/")) in DOCS_MOUNTS:
                continue
            op = routes.get(key)
            if op is None:
                if key in community_stubs:
                    continue
                missing_routes[prefix_of(tid)].append((tid, label, case["title"]))
                record_fields(tid, label, case["title"], expected_fields, None)
                continue
            props = response_field_names(spec, op)
            record_fields(tid, label, case["title"], expected_fields, props or set())

    # ---- Report ----
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append("AI Asset Hub — catalogue ↔ OpenAPI contract validation")
    lines.append("=" * 72)
    lines.append(f"Workbook : {args.xlsx}")
    lines.append(
        f"OpenAPI  : {len(spec.get('paths') or {})} paths, {len(routes)} method+path ops"
    )
    lines.append(f"Cases    : {len(cases)} rows, {len(id_counts)} unique TC_IDs")
    lines.append(f"HTTP refs checked : {checked_http}")
    lines.append(
        f"Field checks      : {checked_fields} (matched routes with expected fields)"
    )
    lines.append(
        f"No HTTP contract  : {len(no_http)} cases (UI/Manual/SDK/startup — not route-flagged)"
    )
    lines.append("")

    if duplicates:
        lines.append("DUPLICATE TC_IDs")
        lines.append("-" * 72)
        for tid, n in duplicates:
            lines.append(f"  {tid}  appears {n} times")
        lines.append("")

    lines.append(
        "MISSING ROUTES (catalogue claims a METHOD+PATH the product does not serve)"
    )
    lines.append("-" * 72)
    if not missing_routes:
        lines.append("  (none)")
    else:
        total_missing_cases = len(
            {t for rows in missing_routes.values() for t, *_ in rows}
        )
        lines.append(
            f"  {total_missing_cases} cases across {len(missing_routes)} prefixes"
        )
        lines.append("")
        for pref in sorted(
            missing_routes, key=lambda p: (-len(missing_routes[p]), p)
        ):
            rows = missing_routes[pref]
            lines.append(f"  [{pref}] {len(rows)} claim(s)")
            for tid, label, title in rows:
                lines.append(f"    {tid:18s}  {label}")
                lines.append(f"    {'':18s}  title: {title}")
    lines.append("")

    lines.append(
        "FICTION FIELDS (Expected Result names a field absent from ALL component schemas)"
    )
    lines.append("-" * 72)
    if not fiction_fields:
        lines.append("  (none)")
    else:
        total_field_cases = len(
            {t for rows in fiction_fields.values() for t, *_ in rows}
        )
        lines.append(
            f"  {total_field_cases} cases across {len(fiction_fields)} prefixes"
        )
        lines.append("")
        for pref in sorted(
            fiction_fields, key=lambda p: (-len(fiction_fields[p]), p)
        ):
            rows = fiction_fields[pref]
            lines.append(f"  [{pref}] {len(rows)} claim(s)")
            for tid, label, title, bad in rows:
                lines.append(f"    {tid:18s}  {label}")
                lines.append(
                    f"    {'':18s}  fiction fields: {', '.join(sorted(bad))}"
                )
                lines.append(f"    {'':18s}  title: {title}")
    lines.append("")

    lines.append(
        "SCHEMA GAPS (WARN — field exists elsewhere but not on this response schema)"
    )
    lines.append("-" * 72)
    if not schema_gaps:
        lines.append("  (none)")
    else:
        total_gap = len({t for rows in schema_gaps.values() for t, *_ in rows})
        lines.append(f"  {total_gap} cases across {len(schema_gaps)} prefixes (non-fatal)")
        lines.append("")
        for pref in sorted(schema_gaps, key=lambda p: (-len(schema_gaps[p]), p)):
            rows = schema_gaps[pref]
            lines.append(f"  [{pref}] {len(rows)} claim(s)")
            for tid, label, title, bad in rows:
                lines.append(f"    {tid:18s}  {label}")
                lines.append(
                    f"    {'':18s}  missing from this response: {', '.join(sorted(bad))}"
                )
                lines.append(f"    {'':18s}  title: {title}")
    lines.append("")

    lines.append("AUTOMATION LABEL INVARIANT")
    lines.append("-" * 72)
    lines.append(
        "  Split : "
        + ", ".join(f"{k} {automation_counts[k]}" for k in sorted(automation_counts))
        + f"  (total {len(cases)})"
    )
    lines.append(
        f"  Evidence source : {results_path if results else '(none — Traceability only)'}"
    )
    lines.append("  Rule  : Automation='P' MUST cite frontend/e2e/<spec>.spec.ts::<title>")
    lines.append("          Automation='Y' MUST NOT be attributed to a Playwright spec")
    _label_titles = {
        "p_trace_missing_citation": "P case Traceability lacks a spec::title citation",
        "p_result_missing_citation": "P case evidence lacks a spec::title citation",
        "y_trace_cites_playwright": "Y case Traceability cites a Playwright spec",
        "y_result_cites_playwright": "Y case evidence cites a Playwright spec",
        "y_in_claims_map": "Y case still listed in UI_PLAYWRIGHT_CLAIMS",
    }
    total_label_violations = sum(len(rows) for rows in label_violations.values())
    if not total_label_violations:
        lines.append("  (no violations)")
    else:
        lines.append(f"  {total_label_violations} violation(s)")
        for kind, title in _label_titles.items():
            rows = label_violations[kind]
            if not rows:
                continue
            lines.append(f"  [{kind}] {len(rows)} — {title}")
            for tid, detail in rows:
                lines.append(f"    {tid:18s}  {detail}")
    lines.append("")

    lines.append("SUMMARY BY PREFIX")
    lines.append("-" * 72)
    all_prefs = sorted(set(missing_routes) | set(fiction_fields) | set(schema_gaps))
    if not all_prefs:
        lines.append("  No contract fiction detected.")
    else:
        lines.append(
            f"  {'PREFIX':10s}  {'MISSING_ROUTES':>14s}  {'FICTION':>8s}  {'GAPS':>6s}"
        )
        for pref in all_prefs:
            lines.append(
                f"  {pref:10s}  {len(missing_routes.get(pref, [])):14d}  "
                f"{len(fiction_fields.get(pref, [])):8d}  "
                f"{len(schema_gaps.get(pref, [])):6d}"
            )
    lines.append("")
    lines.append("=" * 72)

    report = "\n".join(lines)
    print(report)

    summary = {
        "cases": len(cases),
        "unique_ids": len(id_counts),
        "duplicates": duplicates,
        "missing_routes": {
            pref: [
                {"tc_id": t, "claim": p, "title": title} for t, p, title in rows
            ]
            for pref, rows in missing_routes.items()
        },
        "fiction_fields": {
            pref: [
                {
                    "tc_id": t,
                    "claim": p,
                    "title": title,
                    "fields": sorted(bad),
                }
                for t, p, title, bad in rows
            ]
            for pref, rows in fiction_fields.items()
        },
        "schema_gaps": {
            pref: [
                {
                    "tc_id": t,
                    "claim": p,
                    "title": title,
                    "fields": sorted(bad),
                }
                for t, p, title, bad in rows
            ]
            for pref, rows in schema_gaps.items()
        },
        "no_http_count": len(no_http),
        "automation_counts": dict(automation_counts),
        "automation_label_violations": {
            kind: [{"tc_id": t, "detail": d} for t, d in rows]
            for kind, rows in label_violations.items()
            if rows
        },
    }
    if args.json:
        print(json.dumps(summary, indent=2))

    out = ROOT / "docs" / "qa" / "catalogue_contract_validation.txt"
    out.write_text(report + "\n")
    print(f"\nWrote {out}")

    # Gate: duplicates, missing routes, globally invented field names, and any
    # Automation label that claims ownership the evidence does not support.
    # Schema gaps are warnings (genuine product findings stay for the harness).
    if duplicates or missing_routes or fiction_fields or total_label_violations:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
