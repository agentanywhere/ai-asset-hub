"""Fail when public documentation names a repository artefact that does not exist."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT_GLOBS = (
    "*.md",
    "docs/**/*.md",
    "examples/**/*.md",
    "scripts/**/*.md",
    "sdk/**/*.md",
    "deploy/**/*.md",
)
PATH_PREFIXES = (
    ".github/",
    "app/",
    "backend/",
    "deploy/",
    "docs/",
    "examples/",
    "frontend/",
    "scripts/",
    "sdk/",
    "tests/",
)
SOURCE_SUFFIXES = {
    ".cjs",
    ".js",
    ".jsx",
    ".md",
    ".mjs",
    ".py",
    ".sh",
    ".toml",
    ".ts",
    ".tsx",
    ".yaml",
    ".yml",
}
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*]\(([^)]+)\)")
LOCAL_COMMAND_RE = re.compile(
    r"(?:^|[;&|]\s*|\n)\s*(?:python3?|bash|node)\s+"
    r"([A-Za-z0-9_./-]+\.(?:py|sh|mjs|cjs))\b"
)
DOT_SLASH_RE = re.compile(r"(?:^|[\s;&|])(\./[A-Za-z0-9_./-]+)")
MAKE_RE = re.compile(r"(?:^|\n|[;&|]\s*)\s*make\s+([A-Za-z0-9_.-]+)")
NPM_RE = re.compile(r"(?:^|\n|[;&|]\s*)\s*npm\s+run\s+([A-Za-z0-9_:-]+)")


def documents() -> list[Path]:
    found: set[Path] = set()
    for pattern in DOCUMENT_GLOBS:
        found.update(ROOT.glob(pattern))
    notice = ROOT / "NOTICE"
    if notice.exists():
        found.add(notice)
    return sorted(path for path in found if path.is_file())


def ignored_generated_path(value: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--quiet", value],
        cwd=ROOT,
        check=False,
    )
    return result.returncode == 0


def clean_token(value: str) -> str:
    value = value.strip().strip("'\"")
    value = value.removeprefix("./")
    return value.rstrip(".,:;)")


def looks_like_repository_path(value: str, known_basenames: set[str]) -> bool:
    if not value or value.startswith(("/", "~/", "http://", "https://")):
        return False
    if "://" in value or any(marker in value for marker in ("<", ">", "{", "}", "…")):
        return False
    if "=" in value or value.startswith("-"):
        return False
    first = value.split(maxsplit=1)[0]
    if first.startswith(PATH_PREFIXES) or first in {"Makefile", "NOTICE", "LICENSE"}:
        return True
    path = Path(first)
    return path.name in known_basenames and path.suffix in SOURCE_SUFFIXES


def make_targets() -> set[str]:
    targets: set[str] = set()
    for line in (ROOT / "Makefile").read_text().splitlines():
        if line.startswith(("\t", ".", "#")) or ":" not in line:
            continue
        name = line.split(":", 1)[0].strip()
        if name and " " not in name and "=" not in name:
            targets.add(name)
    return targets


def npm_scripts(package_dir: str) -> set[str]:
    package = json.loads((ROOT / package_dir / "package.json").read_text())
    return set(package.get("scripts", {}))


def main() -> int:
    docs = documents()
    tracked = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    known_basenames = {Path(path).name for path in tracked}
    targets = make_targets()
    frontend_scripts = npm_scripts("frontend")
    failures: list[str] = []
    checked_paths: set[str] = set()
    checked_commands = 0

    def check_path(document: Path, line: int, raw: str) -> None:
        value = clean_token(raw.split(maxsplit=1)[0])
        if not value or value in checked_paths and (ROOT / value).exists():
            return
        checked_paths.add(value)
        if any(char in value for char in "*?["):
            parent = ROOT / Path(value).parent
            if parent.exists() and ignored_generated_path(value):
                return
        if (ROOT / value).exists() or ignored_generated_path(value):
            return
        failures.append(f"{document.relative_to(ROOT)}:{line}: missing repository path `{value}`")

    for document in docs:
        text = document.read_text(errors="replace")
        for line_number, line in enumerate(text.splitlines(), 1):
            for raw_target in MARKDOWN_LINK_RE.findall(line):
                target = raw_target.strip().split(maxsplit=1)[0].strip("<>")
                if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                    continue
                target = target.split("#", 1)[0]
                if target and not (document.parent / target).resolve().exists():
                    failures.append(
                        f"{document.relative_to(ROOT)}:{line_number}: "
                        f"broken Markdown link `{target}`"
                    )
            for raw in INLINE_CODE_RE.findall(line):
                if looks_like_repository_path(raw, known_basenames):
                    check_path(document, line_number, raw)

        for match in LOCAL_COMMAND_RE.finditer(text):
            checked_commands += 1
            check_path(document, text.count("\n", 0, match.start()) + 1, match.group(1))
        for match in DOT_SLASH_RE.finditer(text):
            raw = match.group(1)
            if looks_like_repository_path(clean_token(raw), known_basenames):
                checked_commands += 1
                check_path(document, text.count("\n", 0, match.start()) + 1, raw)
        for match in MAKE_RE.finditer(text):
            checked_commands += 1
            target = match.group(1)
            if target not in targets:
                line = text.count("\n", 0, match.start()) + 1
                failures.append(
                    f"{document.relative_to(ROOT)}:{line}: missing Make target `{target}`"
                )
        for match in NPM_RE.finditer(text):
            checked_commands += 1
            script = match.group(1)
            if script not in frontend_scripts:
                line = text.count("\n", 0, match.start()) + 1
                failures.append(
                    f"{document.relative_to(ROOT)}:{line}: "
                    f"missing frontend npm script `{script}`"
                )

    if failures:
        print("Document reference check failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print(
        f"Document reference check passed: {len(docs)} documents, "
        f"{len(checked_paths)} repository paths, {checked_commands} commands"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
