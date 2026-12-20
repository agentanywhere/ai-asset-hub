#!/usr/bin/env python3
"""Generate the public API reference from the Community OpenAPI schema."""
from __future__ import annotations

import argparse
import difflib
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
OUTPUT = ROOT / "docs" / "API-REFERENCE.md"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def _plain_text(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _schema_name(schema: dict[str, Any] | None) -> str:
    if not schema:
        return "Unspecified"
    if "$ref" in schema:
        return f"`{schema['$ref'].rsplit('/', 1)[-1]}`"
    if "const" in schema:
        return f"`{schema['const']}`"
    if "enum" in schema:
        return "enum(" + ", ".join(f"`{item}`" for item in schema["enum"]) + ")"
    for keyword, separator in (("oneOf", " or "), ("anyOf", " or "), ("allOf", " and ")):
        if keyword in schema:
            return separator.join(_schema_name(item) for item in schema[keyword])
    schema_type = schema.get("type")
    if schema_type == "array":
        return f"array of {_schema_name(schema.get('items'))}"
    if schema_type == "object":
        additional = schema.get("additionalProperties")
        if isinstance(additional, dict):
            return f"object with values of {_schema_name(additional)}"
        return "object"
    if schema_type:
        return str(schema_type)
    return "Unspecified"


def _schema_details(schema: dict[str, Any] | None) -> str:
    name = _schema_name(schema)
    if not schema:
        return name
    details: list[str] = []
    if "default" in schema:
        details.append(f"default `{schema['default']}`")
    if "format" in schema:
        details.append(f"format `{schema['format']}`")
    if "minimum" in schema:
        details.append(f"minimum `{schema['minimum']}`")
    if "maximum" in schema:
        details.append(f"maximum `{schema['maximum']}`")
    return f"{name} ({', '.join(details)})" if details else name


def _authentication(
    operation: dict[str, Any],
    schema: dict[str, Any],
) -> str:
    security = operation.get("security", schema.get("security", []))
    if not security:
        return "None documented (public operation)."
    schemes = schema.get("components", {}).get("securitySchemes", {})
    alternatives: list[str] = []
    for requirement in security:
        names: list[str] = []
        for name in sorted(requirement):
            definition = schemes.get(name, {})
            if definition.get("type") == "http":
                names.append(f"{definition.get('scheme', 'HTTP')} via `Authorization`")
            elif definition.get("type") == "apiKey":
                names.append(
                    f"API key via `{definition.get('name', name)}` "
                    f"({definition.get('in', 'header')})"
                )
            else:
                names.append(name)
        alternatives.append(" and ".join(names))
    return " or ".join(alternatives) + "."


def _parameter_lines(operation: dict[str, Any]) -> list[str]:
    parameters = sorted(
        operation.get("parameters", []),
        key=lambda item: (item.get("in", ""), item.get("name", "")),
    )
    if not parameters:
        return ["- None documented."]
    lines: list[str] = []
    for parameter in parameters:
        requirement = "required" if parameter.get("required") else "optional"
        description = _plain_text(parameter.get("description"))
        suffix = f" {description}" if description else ""
        lines.append(
            f"- `{parameter.get('name', 'unnamed')}` "
            f"({parameter.get('in', 'unknown')}, {requirement}): "
            f"{_schema_details(parameter.get('schema'))}.{suffix}"
        )
    return lines


def _request_body_lines(operation: dict[str, Any]) -> list[str]:
    body = operation.get("requestBody")
    if not body:
        return ["- None documented."]
    requirement = "required" if body.get("required") else "optional"
    content = body.get("content", {})
    if not content:
        return [f"- {requirement.capitalize()}, with no media type or schema documented."]
    return [
        f"- `{media_type}` ({requirement}): {_schema_name(media.get('schema'))}."
        for media_type, media in sorted(content.items())
    ]


def _response_lines(operation: dict[str, Any]) -> list[str]:
    responses = operation.get("responses", {})
    if not responses:
        return ["- None documented."]
    lines: list[str] = []
    for code, response in sorted(responses.items(), key=lambda item: str(item[0])):
        description = _plain_text(response.get("description")) or "No description."
        content = response.get("content", {})
        if content:
            schemas = "; ".join(
                f"`{media_type}`: {_schema_name(media.get('schema'))}"
                for media_type, media in sorted(content.items())
            )
        else:
            schemas = "No response body documented"
        lines.append(f"- `{code}`: {description} Schema: {schemas}.")
    return lines


def generate_reference(schema: dict[str, Any]) -> tuple[str, int]:
    operations: list[tuple[str, str, dict[str, Any]]] = []
    for path, path_item in schema.get("paths", {}).items():
        for method in HTTP_METHODS:
            if method in path_item:
                operations.append((path, method, path_item[method]))
    operations.sort(key=lambda item: (item[0], HTTP_METHODS.index(item[1])))

    info = schema.get("info", {})
    lines = [
        "# Public API Reference",
        "",
        "<!-- Generated by scripts/generate_api_reference.py. Do not edit manually. -->",
        "",
        f"Application: **{_plain_text(info.get('title'))}**  ",
        f"Version: **{_plain_text(info.get('version'))}**  ",
        f"Public operations: **{len(operations)}**",
        "",
        "This reference is generated deterministically from the Community application's "
        "OpenAPI schema. Framework documentation and OpenAPI endpoints are included only "
        "when the application publishes them in that schema.",
        "",
        "Commercial capability stubs are part of the public contract. In Community Edition "
        "they always return HTTP 403. The separately distributed Commercial package is not "
        "required to generate this reference.",
        "",
        "Schema names in backticks refer to OpenAPI component schemas. “Unspecified” means "
        "the OpenAPI operation declares a response or request body without a more specific "
        "schema.",
        "",
    ]

    for path, method, operation in operations:
        summary = _plain_text(operation.get("summary")) or "Untitled operation"
        description = _plain_text(operation.get("description"))
        lines.extend(
            [
                f"## `{method.upper()} {path}`",
                "",
                summary + ".",
            ]
        )
        if description and description.rstrip(".") != summary.rstrip("."):
            lines.extend(["", description])
        lines.extend(
            [
                "",
                f"**Authentication:** {_authentication(operation, schema)}",
                "",
                "**Parameters**",
                "",
                *_parameter_lines(operation),
                "",
                "**Request body**",
                "",
                *_request_body_lines(operation),
                "",
                "**Responses**",
                "",
                *_response_lines(operation),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n", len(operations)


def load_openapi_schema() -> dict[str, Any]:
    os.environ["EDITION"] = "community"
    os.environ["TESTING"] = "1"
    sys.path.insert(0, str(BACKEND))
    from app.main import app

    return app.openapi()


def _check(expected: str, route_count: int) -> int:
    try:
        actual = OUTPUT.read_text(encoding="utf-8")
    except FileNotFoundError:
        actual = ""
    if actual == expected:
        print(f"API reference is current ({route_count} routes).")
        return 0
    diff = "".join(
        difflib.unified_diff(
            actual.splitlines(keepends=True),
            expected.splitlines(keepends=True),
            fromfile="docs/API-REFERENCE.md",
            tofile="generated API reference",
        )
    )
    print(
        "API reference drift detected: docs/API-REFERENCE.md is stale.\n"
        "Run: python scripts/generate_api_reference.py",
        file=sys.stderr,
    )
    print(diff, end="", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate docs/API-REFERENCE.md from the application OpenAPI schema."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero and show a diff when the generated reference is stale.",
    )
    args = parser.parse_args()
    rendered, route_count = generate_reference(load_openapi_schema())
    if args.check:
        return _check(rendered, route_count)
    OUTPUT.write_text(rendered, encoding="utf-8")
    print(f"Generated docs/API-REFERENCE.md with {route_count} routes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
