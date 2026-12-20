"""Resolve the checkout root without encoding a directory depth.

Counting parents from a test file is correct in a checkout
(``backend/tests/unit`` is three levels down) and wrong in the shipping
image, where the same file lives at ``/app/tests/unit`` and ``parents[3]``
is ``/``. Ask git first. If git is missing, walk upwards for a layout that
cannot belong to the backend package alone.

Listing repository files follows the same split: ask git, and if git is
absent or unusable, walk the reconstructed trees the in-image job mounts.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

_REQUIRED_DIRS = ("backend", "docs", "frontend", "scripts", "sdk")
_REQUIRED_FILE = ".env.example"

# The shipping image has no git. The workflow reconstructs the repository
# at the container root by mounting these trees plus ``.env.example``.
FALLBACK_TREES = ("backend", "docs", "frontend", "scripts", "sdk", ".github")
SKIP_WALK_DIR_NAMES = frozenset(
    {
        ".aihub-test",
        ".git",
        ".next",
        ".pytest_cache",
        ".ruff_cache",
        ".turbo",
        "__pycache__",
        "build",
        "coverage",
        "dist",
        "htmlcov",
        "node_modules",
        "playwright-report",
        "route-crawler-shots",
        "test-results",
    }
)
SKIP_WALK_FILE_NAMES = frozenset({"next-env.d.ts"})


def _git_toplevel(start: Path) -> Path | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=start,
            check=False,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, NotADirectoryError, OSError):
        return None
    if proc.returncode != 0:
        return None
    path = proc.stdout.strip()
    return Path(path).resolve() if path else None


def _looks_like_repository(path: Path) -> bool:
    return all((path / name).is_dir() for name in _REQUIRED_DIRS) and (
        path / _REQUIRED_FILE
    ).is_file()


def find_repository_root(start: Path) -> Path | None:
    """Return the repository root, or None if it cannot be established."""
    start = start.resolve()
    git_root = _git_toplevel(start)
    if git_root is not None and _looks_like_repository(git_root):
        return git_root
    if git_root is not None:
        return git_root
    for candidate in [start, *start.parents]:
        if _looks_like_repository(candidate):
            return candidate
    return None


SKIP_NO_REPOSITORY_ROOT = (
    "repository root could not be established "
    "(git rev-parse --show-toplevel failed and no ancestor contained "
    "backend/, docs/, frontend/, scripts/, sdk/ and .env.example); "
    "the repository-level assertion is not being verified"
)


def git_tracked_paths(root: Path) -> list[Path] | None:
    """Return git-tracked paths, or None when git cannot answer.

    Missing binary, unusable working directory, and a non-repository
    directory are all ``None``. An empty successful listing is ``[]``.
    """
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=root,
            check=False,
            capture_output=True,
        )
    except (FileNotFoundError, NotADirectoryError, OSError):
        return None
    if proc.returncode != 0:
        return None
    return [Path(raw.decode()) for raw in proc.stdout.split(b"\0") if raw]


def walk_reconstructed_tree(root: Path) -> list[Path]:
    """Scan the mounted or checked-out trees when git is unavailable."""
    paths: list[Path] = []
    seen: set[Path] = set()

    def _add(relative: Path) -> None:
        if relative not in seen:
            seen.add(relative)
            paths.append(relative)

    for name in FALLBACK_TREES:
        base = root / name
        if not base.is_dir():
            continue
        for current, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_WALK_DIR_NAMES]
            current_path = Path(current)
            for filename in filenames:
                if filename in SKIP_WALK_FILE_NAMES:
                    continue
                if filename.startswith(".coverage") and filename != ".coveragerc":
                    continue
                if filename.startswith("coverage-") and filename.endswith(
                    (".json", ".xml")
                ):
                    continue
                _add((current_path / filename).relative_to(root))
    for child in root.iterdir():
        if child.is_file():
            _add(Path(child.name))
    return paths


def repository_paths(root: Path) -> list[Path]:
    """Git listing when git can answer, otherwise the reconstructed walk."""
    git_paths = git_tracked_paths(root)
    if git_paths is not None:
        return git_paths
    return walk_reconstructed_tree(root)
