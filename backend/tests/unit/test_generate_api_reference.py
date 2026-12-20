"""Focused contracts for the generated public API reference."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import generate_api_reference as generator  # noqa: E402
from app.core.commercial_routes import COMMERCIAL_ROUTE_MANIFEST  # noqa: E402


def test_generation_is_deterministic_and_covers_public_schema() -> None:
    schema = generator.load_openapi_schema()

    first, first_count = generator.generate_reference(schema)
    second, second_count = generator.generate_reference(schema)

    expected_count = sum(
        method in generator.HTTP_METHODS
        for path_item in schema["paths"].values()
        for method in path_item
    )
    assert first == second
    assert first_count == second_count == expected_count
    assert "/api/docs" not in schema["paths"]
    assert "/api/redoc" not in schema["paths"]
    assert "/openapi.json" not in schema["paths"]


def test_generation_documents_every_commercial_refusal_stub() -> None:
    rendered, _ = generator.generate_reference(generator.load_openapi_schema())

    for method, path in COMMERCIAL_ROUTE_MANIFEST:
        assert f"## `{method} {path}`" in rendered
    assert "In Community Edition they always return HTTP 403" in rendered


def test_check_reports_exact_negative_drift_message(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    output = tmp_path / "API-REFERENCE.md"
    output.write_text("drift\n", encoding="utf-8")
    monkeypatch.setattr(generator, "OUTPUT", output)

    assert generator._check("current\n", 1) == 1

    assert capsys.readouterr().err == (
        "API reference drift detected: docs/API-REFERENCE.md is stale.\n"
        "Run: python scripts/generate_api_reference.py\n"
        "--- docs/API-REFERENCE.md\n"
        "+++ generated API reference\n"
        "@@ -1 +1 @@\n"
        "-drift\n"
        "+current\n"
    )
