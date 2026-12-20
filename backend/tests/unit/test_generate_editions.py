"""Focused contracts for the generated edition guide."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import generate_editions as generator  # noqa: E402
from app.core.commercial_routes import COMMERCIAL_ROUTE_MANIFEST  # noqa: E402


def test_generation_is_deterministic_and_manifest_derived() -> None:
    first, first_count = generator.generate_editions()
    second, second_count = generator.generate_editions()

    assert first == second
    assert first_count == second_count == len(COMMERCIAL_ROUTE_MANIFEST) == 89

    heading = "## Commercial operations (89)\n"
    operation_section = first.split(heading, maxsplit=1)[1]
    rendered_operations = {
        line.removeprefix("- `").removesuffix("`")
        for line in operation_section.splitlines()
        if line.startswith("- `")
    }
    expected_operations = {
        f"{method} {path}" for method, path in COMMERCIAL_ROUTE_MANIFEST
    }
    assert rendered_operations == expected_operations
    assert operation_section.index("DELETE ") < operation_section.index("GET ")
    assert operation_section.index("GET ") < operation_section.index("PATCH ")
    assert operation_section.index("PATCH ") < operation_section.index("POST ")
    assert operation_section.index("POST ") < operation_section.index("PUT ")


def test_guide_states_the_edition_contract_honestly() -> None:
    rendered, _ = generator.generate_editions()

    assert "complete open-source catalogue, custody and audit core" in rendered
    assert "Community is deliberately single-tenant" in rendered
    assert generator.REFUSAL_BODY in rendered
    assert "HTTP 404 would leave a client unable to distinguish" in rendered
    assert "compare the manifest and Community schema in both directions" in rendered
    assert 'curl -s "$HUB/api/v1/edition"' in rendered
    assert "first command prints `True`" in rendered


def test_check_reports_exact_negative_drift_message(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    output = tmp_path / "EDITIONS.md"
    output.write_text("deliberate mismatch\n", encoding="utf-8")
    monkeypatch.setattr(generator, "OUTPUT", output)

    assert generator._check("current\n", 89) == 1

    assert capsys.readouterr().err == (
        "Edition guide drift detected: docs/EDITIONS.md is stale.\n"
        "Run: python scripts/generate_editions.py\n"
        "--- docs/EDITIONS.md\n"
        "+++ generated edition guide\n"
        "@@ -1 +1 @@\n"
        "-deliberate mismatch\n"
        "+current\n"
    )


def test_checked_in_guide_is_current() -> None:
    rendered, route_count = generator.generate_editions()

    assert route_count == 89
    assert generator.OUTPUT.read_text(encoding="utf-8") == rendered
