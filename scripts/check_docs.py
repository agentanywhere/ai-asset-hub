#!/usr/bin/env python3
"""Check the documentation as code. Standard library only.

This script extends ``scripts/check_document_references.py`` rather than
duplicating it. It first runs that check (repository paths, Make targets, npm
scripts and relative Markdown link targets), then adds the checks it does not
make:

1. Anchors. A link such as ``docs/DOCKER.md#generating-a-custody-signing-key``
   must name a heading (GitHub slug rules) or an explicit ``id``/``name``
   anchor in the target file. Same-page ``#anchor`` links are checked too.
2. The documentation map. Every Markdown page under ``docs/`` must be linked
   from ``docs/README.md``.
3. SDK calls. Every ``client.<method>(`` written in a Python code block must
   be a method of ``ai_asset_hub.Client`` in ``sdk/python``.
4. The configuration reference. Every field of the API ``Settings`` class and
   every environment variable the API reads directly must appear in
   ``docs/CONFIGURATION.md``; every variable that page documents must be read
   by the code or named in a Compose or example environment file.
5. The Makefile and Helm references. Every Make target and every Helm value
   key must appear in its reference page.

Run from anywhere:

    python scripts/check_docs.py

Exit status is 0 when every check passes and 1 otherwise.
"""
from __future__ import annotations

import ast
import importlib.util
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DOC_MAP = DOCS / "README.md"
SDK_CLIENT = ROOT / "sdk" / "python" / "src" / "ai_asset_hub" / "client.py"
SETTINGS_FILE = ROOT / "backend" / "app" / "core" / "config.py"
APP_DIR = ROOT / "backend" / "app"
CONFIGURATION_DOC = DOCS / "CONFIGURATION.md"
MAKEFILE = ROOT / "Makefile"
MAKEFILE_DOC = DOCS / "reference" / "makefile.md"
HELM_VALUES = ROOT / "deploy" / "helm" / "ai-asset-hub" / "values.yaml"
HELM_DOC = DOCS / "reference" / "helm-values.md"
ENVIRONMENT_FILES = (
    ".env.example",
    "backend/.env.example",
    "docker-compose.prod.env.example",
    "docker-compose.yml",
    "docker-compose.prod.yml",
    "docker-compose.test.yml",
    "docker-compose.cov.yml",
)

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
HTML_ANCHOR_RE = re.compile(r"""<a\s+(?:[^>]*?\s)?(?:id|name)=["']([^"']+)["']""", re.IGNORECASE)
SDK_CALL_RE = re.compile(r"\bclient\.([A-Za-z_][A-Za-z0-9_]*)\s*\(")
CONFIG_ROW_RE = re.compile(r"^\|\s*`([A-Z][A-Z0-9_]*)`\s*\|")
ENV_KEY_RE = re.compile(r"(?m)^\s*#?\s*-?\s*([A-Z][A-Z0-9_]*)\s*[=:]")
COMPOSE_INTERP_RE = re.compile(r"\$\{([A-Z][A-Z0-9_]*)")
GETENV_RE = re.compile(r"""os\.(?:getenv|environ\.get)\(\s*["']([A-Z][A-Z0-9_]*)["']""")


def _load_reference_checker():
    path = ROOT / "scripts" / "check_document_references.py"
    spec = importlib.util.spec_from_file_location("check_document_references", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REFERENCES = _load_reference_checker()


def markdown_documents() -> list[Path]:
    return [path for path in REFERENCES.documents() if path.suffix == ".md"]


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def prose_lines(text: str) -> list[tuple[int, str, bool]]:
    """Return (line number, line, inside_code_fence) for every line."""
    out: list[tuple[int, str, bool]] = []
    fence: str | None = None
    for number, line in enumerate(text.splitlines(), 1):
        match = FENCE_RE.match(line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker[0] * 3
                out.append((number, line, True))
                continue
            if marker.startswith(fence):
                fence = None
                out.append((number, line, True))
                continue
        out.append((number, line, fence is not None))
    return out


def code_blocks(text: str, languages: set[str]) -> list[tuple[int, str]]:
    """Return (start line, body) for fenced blocks tagged with one of ``languages``."""
    blocks: list[tuple[int, str]] = []
    fence: str | None = None
    keep = False
    start = 0
    body: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        match = FENCE_RE.match(line)
        if match and fence is None:
            fence = match.group(1)[0] * 3
            keep = match.group(2).strip().split(" ")[0].lower() in languages
            start = number + 1
            body = []
            continue
        if match and fence is not None and match.group(1).startswith(fence):
            if keep:
                blocks.append((start, "\n".join(body)))
            fence = None
            continue
        if fence is not None:
            body.append(line)
    return blocks


def github_slug(heading: str) -> str:
    """Approximate GitHub's heading anchor algorithm."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.strip().lower()
    kept = []
    for char in text:
        category = unicodedata.category(char)
        if char in {" ", "-", "_"} or category[0] in {"L", "N"} or category == "Mn":
            kept.append(char)
    return "".join(kept).replace(" ", "-")


def anchors_for(path: Path, cache: dict[Path, set[str]]) -> set[str]:
    if path in cache:
        return cache[path]
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    text = path.read_text(errors="replace")
    for _, line, in_code in prose_lines(text):
        anchors.update(match.group(1) for match in HTML_ANCHOR_RE.finditer(line))
        if in_code:
            continue
        heading = HEADING_RE.match(line)
        if not heading:
            continue
        slug = github_slug(heading.group(2))
        if slug in counts:
            counts[slug] += 1
            anchors.add(f"{slug}-{counts[slug]}")
        else:
            counts[slug] = 0
            anchors.add(slug)
    cache[path] = anchors
    return anchors


def check_anchors(documents: list[Path]) -> tuple[list[str], int]:
    failures: list[str] = []
    cache: dict[Path, set[str]] = {}
    checked = 0
    for document in documents:
        text = document.read_text(errors="replace")
        for number, line, in_code in prose_lines(text):
            if in_code:
                continue
            for raw in REFERENCES.MARKDOWN_LINK_RE.findall(line):
                target = raw.strip().split(maxsplit=1)[0].strip("<>")
                if "#" not in target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                file_part, fragment = target.split("#", 1)
                destination = (document.parent / file_part).resolve() if file_part else document
                if destination.suffix != ".md" or not destination.is_file():
                    continue
                checked += 1
                if fragment not in anchors_for(destination, cache):
                    failures.append(
                        f"{rel(document)}:{number}: broken anchor `#{fragment}` in {rel(destination)}"
                    )
    return failures, checked


def check_doc_map() -> list[str]:
    if not DOC_MAP.is_file():
        return ["docs/README.md (the documentation map) is missing"]
    linked: set[Path] = set()
    for raw in REFERENCES.MARKDOWN_LINK_RE.findall(DOC_MAP.read_text()):
        target = raw.strip().split(maxsplit=1)[0].strip("<>").split("#", 1)[0]
        if target and not target.startswith(("http://", "https://", "mailto:")):
            linked.add((DOC_MAP.parent / target).resolve())
    failures = []
    for page in sorted(DOCS.rglob("*.md")):
        if page.resolve() == DOC_MAP.resolve():
            continue
        if page.resolve() not in linked:
            failures.append(f"{rel(page)}: not linked from docs/README.md")
    return failures


def sdk_client_methods() -> set[str]:
    tree = ast.parse(SDK_CLIENT.read_text())
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "Client":
            return {
                item.name
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
    raise RuntimeError("class Client not found in the SDK")


def check_sdk_calls(documents: list[Path]) -> tuple[list[str], int]:
    methods = sdk_client_methods()
    failures: list[str] = []
    checked = 0
    for document in documents:
        text = document.read_text(errors="replace")
        for start, body in code_blocks(text, {"python", "py"}):
            for offset, line in enumerate(body.splitlines()):
                for name in SDK_CALL_RE.findall(line):
                    checked += 1
                    if name not in methods:
                        failures.append(
                            f"{rel(document)}:{start + offset}: `client.{name}()` "
                            "is not a method of ai_asset_hub.Client"
                        )
    return failures, checked


def settings_variables() -> set[str]:
    tree = ast.parse(SETTINGS_FILE.read_text())
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "Settings":
            return {
                item.target.id.upper()
                for item in node.body
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
            }
    raise RuntimeError("class Settings not found")


def direct_environment_reads() -> set[str]:
    names: set[str] = set()
    for path in APP_DIR.rglob("*.py"):
        names.update(GETENV_RE.findall(path.read_text(errors="replace")))
    return names


def environment_file_variables() -> set[str]:
    names: set[str] = set()
    for relative in ENVIRONMENT_FILES:
        path = ROOT / relative
        if not path.is_file():
            continue
        text = path.read_text(errors="replace")
        names.update(ENV_KEY_RE.findall(text))
        names.update(COMPOSE_INTERP_RE.findall(text))
    return names


def check_configuration_reference() -> tuple[list[str], int]:
    documented: set[str] = set()
    for line in CONFIGURATION_DOC.read_text().splitlines():
        match = CONFIG_ROW_RE.match(line)
        if match:
            documented.add(match.group(1))
    code = settings_variables() | direct_environment_reads()
    known = code | environment_file_variables()
    failures = [
        f"docs/CONFIGURATION.md: `{name}` is read by the API but not documented"
        for name in sorted(code - documented)
    ]
    failures += [
        f"docs/CONFIGURATION.md: `{name}` is documented but neither read by the API "
        "nor named in a Compose or example environment file"
        for name in sorted(documented - known)
    ]
    return failures, len(documented)


def make_targets() -> set[str]:
    targets: set[str] = set()
    for line in MAKEFILE.read_text().splitlines():
        if line.startswith(("\t", ".", "#", " ")) or ":" not in line:
            continue
        name = line.split(":", 1)[0].strip()
        if name and " " not in name and "=" not in name:
            targets.add(name)
    return targets


def helm_value_keys() -> set[str]:
    """Dotted keys of the mapping entries in values.yaml, excluding list items."""
    keys: set[str] = set()
    stack: list[tuple[int, str]] = []
    list_indent: int | None = None
    for raw in HELM_VALUES.read_text().splitlines():
        line = raw.split(" #", 1)[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if list_indent is not None and indent > list_indent:
            continue
        list_indent = None
        if stripped.startswith("- "):
            list_indent = indent
            continue
        if ":" not in stripped:
            continue
        key = stripped.split(":", 1)[0].strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        dotted = ".".join([part for _, part in stack] + [key])
        keys.add(dotted)
        stack.append((indent, key))
    return keys


def check_named_in(page: Path, names: set[str], what: str) -> list[str]:
    if not page.is_file():
        return [f"{rel(page)} is missing"]
    text = page.read_text()
    return [
        f"{rel(page)}: {what} `{name}` is not documented"
        for name in sorted(names)
        if f"`{name}`" not in text
    ]


def main() -> int:
    print("1/2 repository references (scripts/check_document_references.py)")
    reference_status = REFERENCES.main()

    print("2/2 anchors, documentation map, SDK calls and reference completeness")
    documents = markdown_documents()
    failures: list[str] = []
    anchor_failures, anchors_checked = check_anchors(documents)
    failures += anchor_failures
    failures += check_doc_map()
    sdk_failures, sdk_checked = check_sdk_calls(documents)
    failures += sdk_failures
    config_failures, config_documented = check_configuration_reference()
    failures += config_failures
    failures += check_named_in(MAKEFILE_DOC, make_targets(), "Make target")
    failures += check_named_in(HELM_DOC, helm_value_keys(), "Helm value")

    if failures:
        print("Documentation check failed:")
        for failure in failures:
            print(f"- {failure}")
    else:
        print(
            f"Documentation check passed: {len(documents)} Markdown documents, "
            f"{anchors_checked} anchored links, {sdk_checked} SDK calls, "
            f"{config_documented} configuration variables"
        )
    return 1 if failures or reference_status else 0


if __name__ == "__main__":
    sys.exit(main())
