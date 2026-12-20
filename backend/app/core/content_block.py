"""Content-block and lifecycle validation helpers (Phase 1)."""
from __future__ import annotations

from typing import Final

CONTENT_KINDS: Final[frozenset[str]] = frozenset(
    {"none", "uploaded", "external_uri", "artifact_ref", "inline", "endpoint"}
)

_URI_PREFIXES: Final[tuple[str, ...]] = (
    "http://",
    "https://",
    "s3://",
    "gs://",
    "abfss://",
    "hf://",
    "mlflow://",
    "oci://",
    "file://",
)


def classify_legacy_storage_path(
    path: str | None,
) -> tuple[str, str | None, str | None]:
    """Map a legacy storage_path into (content_kind, storage_path, external_uri).

    URI-shaped values become ``external_uri`` (storage_path cleared). Plain object
    keys become ``uploaded``. Empty becomes ``none``.
    """
    if path is None or not str(path).strip():
        return ("none", None, None)
    p = str(path).strip()
    lower = p.lower()
    if any(lower.startswith(pref) for pref in _URI_PREFIXES):
        return ("external_uri", None, p)
    return ("uploaded", p, None)

LIFECYCLE_STATUSES: Final[frozenset[str]] = frozenset(
    {"draft", "published", "deprecated", "retired"}
)

LIFECYCLE_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    "draft": frozenset({"published"}),
    "published": frozenset({"deprecated"}),
    "deprecated": frozenset({"retired", "published"}),
    "retired": frozenset(),
}


def validate_content_block_fields(
    *,
    content_kind: str,
    storage_path: str | None = None,
    external_uri: str | None = None,
    artifact_id: str | None = None,
    inline_content: str | None = None,
    endpoint_url: str | None = None,
) -> None:
    """Raise ValueError when content_kind and source fields are inconsistent."""
    kind = (content_kind or "").strip()
    if kind not in CONTENT_KINDS:
        raise ValueError(f"Unknown content_kind {content_kind!r}")

    sources = {
        "storage_path": storage_path,
        "external_uri": external_uri,
        "artifact_id": artifact_id,
        "inline_content": inline_content,
        "endpoint_url": endpoint_url,
    }
    present = {k for k, v in sources.items() if v is not None and str(v).strip() != ""}

    required: dict[str, str] = {
        "none": "",
        "uploaded": "storage_path",
        "external_uri": "external_uri",
        "artifact_ref": "artifact_id",
        "inline": "inline_content",
        "endpoint": "endpoint_url",
    }
    need = required[kind]
    if kind == "none":
        if present:
            raise ValueError(
                f"content_kind='none' must not set a source; got {sorted(present)}"
            )
        return
    if need not in present:
        raise ValueError(f"content_kind={kind!r} requires {need}")
    extras = present - {need}
    if extras:
        raise ValueError(
            f"content_kind={kind!r} allows only {need}; also set {sorted(extras)}"
        )


def validate_lifecycle_transition(current: str, target: str) -> None:
    """Raise ValueError when the lifecycle edge is forbidden."""
    cur = (current or "").strip()
    tgt = (target or "").strip()
    if cur not in LIFECYCLE_STATUSES:
        raise ValueError(f"Unknown lifecycle_status {current!r}")
    if tgt not in LIFECYCLE_STATUSES:
        raise ValueError(f"Unknown lifecycle_status {target!r}")
    if cur == tgt:
        raise ValueError(f"Same-state lifecycle transition rejected: {cur!r}")
    allowed = LIFECYCLE_TRANSITIONS.get(cur, frozenset())
    if tgt not in allowed:
        raise ValueError(f"Forbidden lifecycle transition {cur!r} → {tgt!r}")
