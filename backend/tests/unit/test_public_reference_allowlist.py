"""Keep repository and host references within the public project boundary."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.repository_root import SKIP_NO_REPOSITORY_ROOT, find_repository_root, repository_paths

ROOT = find_repository_root(Path(__file__).resolve().parent)

# Host measured 621 tokens across 322 locations on 31 August 2026. A scan
# that returns fewer than 200 tokens, or fewer than 80 tracked files, is not
# this repository. Reporting a count is not asserting one; without these
# floors an empty walk passes.
MIN_TRACKED_FILES = 80
MIN_TOKENS = 200

# Lockfiles are generated dependency manifests. Their upstream package URLs and
# integrity metadata are governed by their package managers, not project prose.
LOCKFILE_NAMES = {
    "Pipfile.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "poetry.lock",
    "yarn.lock",
}

# Binary assets cannot contain contributor-facing references that can be
# reviewed as text. NUL-bearing files and non-UTF-8 files are therefore skipped.
HOST_RE = re.compile(
    r"(?i)(?:(?:https?|ssh|git)://|git@)([a-z0-9.-]+)"
    r"|(?<![\w.-])((?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|local|test|example|invalid))"
    r"(?![\w.-])"
)
GITHUB_REPOSITORY_RE = re.compile(
    r"(?i)https?://github\.com/([a-z0-9_.-]+/[a-z0-9_.-]+)"
)
URL_SCHEME_PATTERN = r"(?:https?|ssh|git)"
GIT_REPOSITORY_RE = re.compile(
    rf"(?i)(?:{URL_SCHEME_PATTERN}://(?:git@)?|git@)"
    r"([a-z0-9.-]+)(?:/|:)([a-z0-9_.-]+/[a-z0-9_.-]+?)\.git"
)
IMAGE_RE = re.compile(r"(?m)^[ \t]*image:[ \t]*[\"']?([^\s\"'#]+)")

ALLOWED_REPOSITORIES = {
    "github.com::agentanywhere/ai-asset-hub",
    "github.com::aquasecurity/trivy",
    "github.com::mozilla/inclusion",
    # Source of the SeaweedFS object-store image named in NOTICE.
    "github.com::seaweedfs/seaweedfs",
}

ALLOWED_HOSTS = {
    # Temporary container name in the MinIO-to-SeaweedFS copy steps
    # (docs/BACKUP-AND-UPGRADE.md).
    "aihub-old-minio",
    "alertmanager",
    "alembic.sqlalchemy.org",
    "allenai.org",
    "api",
    "api.openai.com",
    "arxiv.org",
    "cols.org",
    "developercertificate.org",
    "entry.dev",
    "events.pagerduty.com",
    "ex",
    "frontend",
    "ghcr.io",
    "github.com",
    "host.docker.internal",
    # Placeholder "production-shaped host" in test_auth_cookie_secure.py,
    # parametrized alongside hub.example.com; not a real ShepHertz hostname.
    "hub.internal",
    "huggingface.co",
    "img.shields.io",
    "localhost",
    "mcr.microsoft.com",
    "quay.io",
    "raw.githubusercontent.com",
    "react.dev",
    "schemas.xmlsoap.org",
    # Compose service name of the bundled object store.
    "seaweedfs",
    "sp.org",
    "svc",
    "test",
    "testserver",
    "tools.example",
    "ui.shadcn.com",
    "vault.azure.net",
    "webhook",
    "www.apache.org",
    "www.contributor-covenant.org",
    "www.w3.org",
    "x",
    "224.0.0.1",
}

ALLOWED_IMAGES = {
    # SeaweedFS (Apache-2.0) object store, the image the SeaweedFS README
    # publishes on Docker Hub.
    "chrislusf/seaweedfs",
    "curlimages/curl",
    "ghcr.io/agentanywhere/ai-asset-hub-api",
    "ghcr.io/agentanywhere/ai-asset-hub-frontend",
    "ghcr.io/mlflow/mlflow",
    "mailhog/mailhog",
    "mcr.microsoft.com/azure-storage/azurite",
    "postgres",
    "python",
    "quay.io/keycloak/keycloak",
    "redis",
}


@dataclass(frozen=True, order=True)
class Reference:
    kind: str
    value: str
    path: str


def _tracked_paths() -> list[Path]:
    if ROOT is None:
        pytest.skip(SKIP_NO_REPOSITORY_ROOT)
    return repository_paths(ROOT)


def _text_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for relative in _tracked_paths():
        if relative.name in LOCKFILE_NAMES or relative.name.endswith(".lock"):
            continue
        path = ROOT / relative
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        files.append((relative, text))
    return files


def _image_name(value: str) -> str:
    without_digest = value.split("@", 1)[0]
    final_slash = without_digest.rfind("/")
    final_colon = without_digest.find(":", final_slash + 1)
    return (
        without_digest[:final_colon]
        if final_colon > final_slash
        else without_digest
    )


def _extract_references() -> list[Reference]:
    references: list[Reference] = []
    for relative, text in _text_files():
        for match in HOST_RE.finditer(text):
            value = (match.group(1) or match.group(2)).lower().rstrip(".")
            references.append(Reference("host", value, str(relative)))
        for match in GITHUB_REPOSITORY_RE.finditer(text):
            coordinate = match.group(1).lower().removesuffix(".git")
            value = "github.com::" + coordinate
            if coordinate.split("/", 1)[0] != "advisories":
                references.append(Reference("repository", value, str(relative)))
        for match in GIT_REPOSITORY_RE.finditer(text):
            value = f"{match.group(1).lower()}::{match.group(2).lower()}"
            references.append(Reference("repository", value, str(relative)))
        if relative.suffix in {".yml", ".yaml"}:
            for match in IMAGE_RE.finditer(text):
                value = match.group(1).lower()
                if not value.startswith(("${", "{{")):
                    references.append(
                        Reference("image", _image_name(value), str(relative))
                    )
    return references


def _allowed_host(host: str) -> bool:
    if host in ALLOWED_HOSTS:
        return True
    if host in {"agentanywhere.ai", "shephertz.com"}:
        return True
    if host == "example.com":
        return True
    if host.endswith((".example", ".example.com", ".test", ".invalid", ".local")):
        return True
    if host in {"acme.com", "company.com", "test.com", "yourcompany.com"}:
        return True
    if host.endswith(
        (
            ".blob.core.windows.net",
            ".k8s.io",
            ".kubernetes.io",
            ".vault.azure.net",
        )
    ):
        return True
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return False


def test_tracked_external_references_are_allowlisted() -> None:
    if ROOT is None:
        pytest.skip(SKIP_NO_REPOSITORY_ROOT)
    tracked = _tracked_paths()
    assert len(tracked) >= MIN_TRACKED_FILES, (
        f"tracked file scan too small: {len(tracked)} < {MIN_TRACKED_FILES}"
    )
    references = _extract_references()
    print(
        "external-reference allowlist examined "
        f"{len(references)} tokens ({len(set(references))} unique locations) "
        f"across {len(tracked)} tracked files"
    )
    assert len(references) >= MIN_TOKENS, (
        f"token extraction too small: {len(references)} < {MIN_TOKENS}"
    )

    unexpected = [
        reference
        for reference in references
        if not (
            (reference.kind == "host" and _allowed_host(reference.value))
            or (
                reference.kind == "repository"
                and reference.value in ALLOWED_REPOSITORIES
            )
            or (reference.kind == "image" and reference.value in ALLOWED_IMAGES)
        )
    ]
    assert not unexpected, "unapproved external references:\n" + "\n".join(
        f"{reference.path}: {reference.kind} {reference.value}"
        for reference in sorted(unexpected)
    )
