"""Fail when a tracked script names a repository file that does not exist.

The document-reference check confirms that a documented command's file exists.
It does not read the scripts themselves. A production path that calls a missing
helper therefore stays green until a stranger runs it.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.repository_root import (
    SKIP_NO_REPOSITORY_ROOT,
    find_repository_root,
    git_tracked_paths,
    walk_reconstructed_tree,
)

ROOT = find_repository_root(Path(__file__).resolve().parent)

# Measured on this tree after the missing-helper sweep: dozens of scripts and
# well over a hundred path tokens. A scan that matches nothing is not this
# repository. Reporting a count is not asserting one.
MIN_SCRIPTS = 20
MIN_REFERENCES = 40

_SCRIPT_SUFFIXES = {".py", ".sh", ".cjs", ".js"}
_SCRIPT_DIR_PREFIXES = (
    "scripts/",
    "backend/scripts/",
    "frontend/scripts/",
)
_PATH_RE = re.compile(
    r"(?<![\w./])("
    r"(?:scripts|backend/scripts|frontend/scripts|backend/app|backend/tests|"
    r"docs|examples|deploy)/"
    r"[A-Za-z0-9_./-]+\."
    r"(?:py|sh|cjs|js|yml|yaml|md|txt)"
    r")"
)
_CONTAINER_RE = re.compile(
    r"(?<![\w.])(/app/scripts/[A-Za-z0-9_./-]+\.py)"
)
_CONTAINER_TO_REPO = ("/app/scripts/", "backend/scripts/")


def _script_paths(all_paths: list[Path]) -> list[Path]:
    paths: list[Path] = []
    for relative in all_paths:
        if relative.suffix not in _SCRIPT_SUFFIXES:
            continue
        posix = relative.as_posix()
        if posix.startswith(_SCRIPT_DIR_PREFIXES):
            paths.append(relative)
    return paths


def _repo_path_for(token: str) -> str:
    prefix, mapped = _CONTAINER_TO_REPO
    if token.startswith(prefix):
        return mapped + token[len(prefix) :]
    return token


def test_tracked_scripts_reference_existing_repository_files() -> None:
    if ROOT is None:
        pytest.skip(SKIP_NO_REPOSITORY_ROOT)

    git_listing = git_tracked_paths(ROOT)
    source = "git" if git_listing is not None else "walk"
    all_paths = git_listing if git_listing is not None else walk_reconstructed_tree(ROOT)
    scripts = _script_paths(all_paths)
    assert len(scripts) >= MIN_SCRIPTS, (
        f"script scan too small ({source}): {len(scripts)} < {MIN_SCRIPTS}"
    )

    missing: list[str] = []
    examined = 0
    for relative in scripts:
        text = (ROOT / relative).read_text(encoding="utf-8", errors="replace")
        tokens = list(_PATH_RE.findall(text)) + list(_CONTAINER_RE.findall(text))
        for token in tokens:
            examined += 1
            repo_path = _repo_path_for(token)
            if not (ROOT / repo_path).is_file():
                missing.append(f"{relative.as_posix()}: {token} -> {repo_path}")

    print(
        "script-file reference scan examined "
        f"{examined} path tokens across {len(scripts)} tracked scripts "
        f"(path source={source})"
    )
    assert examined >= MIN_REFERENCES, (
        f"reference scan too small ({source}): {examined} < {MIN_REFERENCES}"
    )
    assert not missing, "scripts name repository files that do not exist:\n" + "\n".join(
        missing
    )
