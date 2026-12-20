"""Unified content attach / verify / lifecycle for versioned assets (Phase 2)."""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, BinaryIO, Iterator
from urllib.parse import urlparse

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.catalog_access import catalog_access_predicate
from app.core.config import get_settings, settings
from app.core.tenancy import catalog_asset_scope
from app.core.content_block import validate_content_block_fields
from app.core.governance_retention import resource_has_active_legal_hold
from app.core.org_quotas import ensure_storage_headroom
from app.core.storage.placement import resolve_storage_backend
from app.core.url_guard import UrlGuardError, fetch_validated_url, validate_outbound_url
from app.models.artifact_asset import ArtifactAsset
from app.models.organization import Organization

log = logging.getLogger(__name__)

# Schemes accepted as external_uri by asset family (plan 2.4).
_SCHEME_ALLOW: dict[str, frozenset[str]] = {
    "model": frozenset({"s3", "gs", "abfss", "https", "http", "mlflow", "hf", "oci", "file"}),
    "dataset": frozenset({"s3", "gs", "abfss", "https", "http", "hf", "oci", "file"}),
    "prompt": frozenset({"https", "http", "file"}),
    "module": frozenset({"s3", "https", "http", "oci", "file"}),
    "artifact": frozenset({"s3", "gs", "https", "http", "file"}),
    "application": frozenset({"https", "http"}),
    "tool": frozenset({"https", "http"}),
}


@dataclass(frozen=True)
class ContentResult:
    content_kind: str
    storage_path: str | None = None
    external_uri: str | None = None
    artifact_id: str | None = None
    inline_content: str | None = None
    endpoint_url: str | None = None
    checksum_sha256: str | None = None
    file_size: int | None = None
    content_type: str | None = None


@dataclass(frozen=True)
class PresignedUpload:
    upload_url: str
    object_key: str
    expires_seconds: int


@dataclass(frozen=True)
class VerificationResult:
    ok: bool
    content_kind: str
    detail: str
    http_status: int | None = None
    etag: str | None = None
    content_length: int | None = None
    checksum_sha256: str | None = None
    checksum_match: bool | None = None


class ContentConflictError(ValueError):
    """Version already has content and replace was not requested."""


def _clear_sources(version: Any) -> None:
    version.content_kind = "none"
    version.storage_path = None
    version.external_uri = None
    version.artifact_id = None
    version.inline_content = None
    version.endpoint_url = None
    version.checksum_sha256 = None
    version.checksum_verified_at = None
    version.file_size = None
    version.content_type = None
    version.media_type = None
    if hasattr(version, "legacy_storage_path"):
        version.legacy_storage_path = None


def _apply_result(version: Any, result: ContentResult) -> None:
    validate_content_block_fields(
        content_kind=result.content_kind,
        storage_path=result.storage_path,
        external_uri=result.external_uri,
        artifact_id=result.artifact_id,
        inline_content=result.inline_content,
        endpoint_url=result.endpoint_url,
    )
    version.content_kind = result.content_kind
    version.storage_path = result.storage_path
    version.external_uri = result.external_uri
    # artifact_versions.artifact_id is the parent FK, not a content-ref column.
    if getattr(version, "__tablename__", None) != "artifact_versions":
        version.artifact_id = result.artifact_id
    version.inline_content = result.inline_content
    version.endpoint_url = result.endpoint_url
    version.checksum_sha256 = result.checksum_sha256
    version.file_size = result.file_size
    version.content_type = result.content_type
    version.checksum_verified_at = None
    if hasattr(version, "legacy_storage_path"):
        version.legacy_storage_path = None


def _has_content(version: Any) -> bool:
    return (getattr(version, "content_kind", None) or "none") != "none"


def _ensure_replaceable(version: Any, *, replace: bool) -> str | None:
    """Return previous storage_path if replacing an uploaded object."""
    if not _has_content(version):
        return None
    if not replace:
        raise ContentConflictError("Version already has content; pass replace=True to overwrite")
    prev = version.storage_path if version.content_kind == "uploaded" else None
    return prev


def object_key_for(asset_type: str, asset_id: str, version_id: str, filename: str) -> str:
    safe = (filename or "blob").replace("/", "_").replace("\\", "_")
    return f"{asset_type}s/{asset_id}/versions/{version_id}/{safe}"


async def _org_kms(db: AsyncSession, org_id: str | None) -> str | None:
    if not org_id:
        return None
    org = await db.get(Organization, org_id)
    return org.kms_key_reference if org else None


async def attach_uploaded(
    db: AsyncSession,
    version: Any,
    upload: UploadFile | BinaryIO,
    *,
    org_id: str | None,
    asset_type: str,
    asset_id: str,
    filename: str | None = None,
    content_type: str | None = None,
    content_length: int | None = None,
    replace: bool = False,
) -> ContentResult:
    """Stream upload into object storage and attach as content_kind=uploaded."""
    prev_key = _ensure_replaceable(version, replace=replace)
    declared = content_length
    if declared is None and hasattr(upload, "size") and upload.size is not None:
        declared = int(upload.size)
    # Pre-flight reservation against declared length when known; else 0 (reconcile later).
    reserve = int(declared or 0)
    if prev_key and version.file_size:
        reserve = max(0, reserve - int(version.file_size))
    if reserve:
        await ensure_storage_headroom(db, org_id, delta_bytes=reserve)

    name = filename or getattr(upload, "filename", None) or "blob"
    ctype = content_type or getattr(upload, "content_type", None) or "application/octet-stream"
    key = object_key_for(asset_type, asset_id, str(version.id), name)
    stream: BinaryIO = upload.file if hasattr(upload, "file") else upload  # type: ignore[assignment]
    kms = await _org_kms(db, org_id)
    backend = _backend_for_version(version)
    size, digest = backend.put_object_streaming(
        key,
        stream,
        content_type=ctype,
        kms_key_reference=kms,
    )
    # Reconcile: if we under-reserved, ensure remaining headroom.
    if declared is not None and size > declared:
        await ensure_storage_headroom(db, org_id, delta_bytes=size - declared)
    elif declared is None:
        await ensure_storage_headroom(db, org_id, delta_bytes=size)

    result = ContentResult(
        content_kind="uploaded",
        storage_path=key,
        checksum_sha256=digest,
        file_size=size,
        content_type=ctype,
    )
    _apply_result(version, result)
    if prev_key and prev_key != key:
        backend.remove_object(prev_key)
    return result


def _schemes_for(asset_type: str) -> frozenset[str]:
    schemes = set(_SCHEME_ALLOW.get(asset_type, frozenset({"https", "http"})))
    if not settings.content_allow_file_uri:
        schemes.discard("file")
    return frozenset(schemes)


async def attach_external_uri(
    version: Any,
    uri: str,
    *,
    asset_type: str,
    checksum: str | None = None,
    replace: bool = False,
) -> ContentResult:
    _ensure_replaceable(version, replace=replace)
    schemes = _schemes_for(asset_type)
    parsed = urlparse(uri.strip())
    scheme = (parsed.scheme or "").lower()
    if scheme not in schemes:
        raise ValueError(f"Scheme {scheme!r} is not allowed for {asset_type} external_uri")
    # http(s) go through SSRF guard; opaque schemes (s3, gs, …) are stored after shape check.
    if scheme in {"http", "https"}:
        try:
            validate_outbound_url(
                uri,
                allowed_schemes={"http", "https"},
                allow_private=get_settings().url_guard_allow_private,
            )
        except UrlGuardError as e:
            raise ValueError(str(e)) from e
    elif scheme == "file" and not settings.content_allow_file_uri:
        raise ValueError("file:// URIs are disabled (set CONTENT_ALLOW_FILE_URI=true)")
    result = ContentResult(
        content_kind="external_uri",
        external_uri=uri.strip(),
        checksum_sha256=checksum,
    )
    _apply_result(version, result)
    return result


def _artifact_visibility_predicate(user: Any, *, include_archived: bool = False):
    """Same branch as admin archived listing / ``_access`` on ARTIFACT_CONFIG.

    Production often runs ``tenant_isolation_mode=off``, which makes this
    predicate a no-op until isolation is enabled. Keep the check anyway.
    """
    from app.api.asset_configs import ARTIFACT_CONFIG

    cfg = ARTIFACT_CONFIG
    asset_model = cfg.asset_model
    if not cfg.use_catalog_access_predicate:
        visibility = catalog_asset_scope(
            asset_model.organization_id,
            asset_model.project_id,
            user,
        )
        archived_col = getattr(asset_model, "archived_at", None)
        if archived_col is not None and not include_archived:
            return and_(visibility, archived_col.is_(None))
        return visibility
    kwargs: dict[str, Any] = {"include_archived": include_archived}
    archived_col = getattr(asset_model, "archived_at", None)
    if archived_col is not None:
        kwargs["archived_at_column"] = archived_col
    if cfg.public_column is not None:
        kwargs["public_column"] = cfg.public_column
    return catalog_access_predicate(
        asset_model.organization_id,
        asset_model.project_id,
        asset_model.id,
        asset_model.approval_status,
        cfg.name,
        user,
        **kwargs,
    )


async def _visible_artifact(
    db: AsyncSession,
    artifact_id: str,
    user: Any,
    *,
    include_archived: bool = False,
) -> ArtifactAsset | None:
    stmt = select(ArtifactAsset).where(
        ArtifactAsset.id == artifact_id,
        _artifact_visibility_predicate(user, include_archived=include_archived),
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def attach_artifact_ref(
    db: AsyncSession,
    version: Any,
    artifact_id: str,
    *,
    user: Any,
    replace: bool = False,
) -> ContentResult:
    _ensure_replaceable(version, replace=replace)
    art = await _visible_artifact(db, artifact_id, user, include_archived=False)
    if art is None:
        # 404-equivalent: do not disclose cross-tenant existence at the service layer.
        raise LookupError("Artifact not found")
    result = ContentResult(content_kind="artifact_ref", artifact_id=artifact_id)
    _apply_result(version, result)
    return result


async def attach_inline(version: Any, text: str, *, replace: bool = False) -> ContentResult:
    _ensure_replaceable(version, replace=replace)
    result = ContentResult(content_kind="inline", inline_content=text)
    _apply_result(version, result)
    return result


async def attach_endpoint(
    version: Any,
    url: str,
    *,
    environment: str | None = None,
    replace: bool = False,
) -> ContentResult:
    _ensure_replaceable(version, replace=replace)
    try:
        validate_outbound_url(
            url,
            allowed_schemes={"http", "https"},
            allow_private=get_settings().url_guard_allow_private,
        )
    except UrlGuardError as e:
        raise ValueError(str(e)) from e
    result = ContentResult(content_kind="endpoint", endpoint_url=url.strip())
    _apply_result(version, result)
    if environment and hasattr(version, "deployment_environment"):
        version.deployment_environment = environment
    return result


async def detach(version: Any, *, delete_object: bool = True) -> None:
    """Clear content block; optionally remove uploaded object."""
    key = version.storage_path if version.content_kind == "uploaded" else None
    backend = _backend_for_version(version) if key else None
    _clear_sources(version)
    if delete_object and key and backend is not None:
        backend.remove_object(key)


async def presign_download(version: Any, *, ttl_seconds: int | None = None) -> str:
    if version.content_kind != "uploaded" or not version.storage_path:
        raise ValueError("presign_download requires content_kind=uploaded")
    return _backend_for_version(version).get_presigned_download_url(
        version.storage_path,
        expires_seconds=ttl_seconds,
    )


def _backend_for_version(version: Any):
    """Resolve the storage backend for a version (placement column or deploy default)."""
    return resolve_storage_backend(version)


def parse_bytes_range(range_header: str | None, size: int) -> tuple[int, int] | None:
    """Parse a single ``Range: bytes=…`` header.

    Returns ``(start, end_inclusive)`` or ``None`` when the client wants the full
    object. Raises ``ValueError`` when the range is syntactically invalid or
    unsatisfiable for ``size`` (caller maps to HTTP 416).
    """
    if not range_header:
        return None
    raw = range_header.strip()
    if not raw.lower().startswith("bytes="):
        raise ValueError("only bytes ranges are supported")
    spec = raw.split("=", 1)[1].strip()
    if "," in spec:
        raise ValueError("multiple ranges are not supported")
    if "-" not in spec:
        raise ValueError("malformed bytes range")
    start_s, end_s = spec.split("-", 1)
    if start_s == "" and end_s == "":
        raise ValueError("malformed bytes range")
    if start_s == "":
        # suffix: last N bytes
        suffix = int(end_s)
        if suffix <= 0:
            raise ValueError("invalid suffix length")
        if size == 0:
            raise ValueError("unsatisfiable range")
        start = max(0, size - suffix)
        end = size - 1
        return start, end
    start = int(start_s)
    if start < 0:
        raise ValueError("invalid range start")
    if start >= size:
        raise ValueError("unsatisfiable range")
    if end_s == "":
        end = size - 1
    else:
        end = int(end_s)
        if end < start:
            raise ValueError("invalid range end")
        end = min(end, size - 1)
    return start, end


@dataclass(frozen=True)
class StreamedContent:
    """Metadata + chunk iterator for ``GET …/content/download``."""

    chunks: Iterator[bytes]
    content_type: str
    content_length: int
    total_size: int
    start: int
    end: int
    partial: bool
    checksum_sha256: str | None
    filename: str | None


def open_uploaded_content_stream(
    version: Any,
    *,
    range_header: str | None = None,
    chunk_size: int = 8 * 1024 * 1024,
) -> StreamedContent:
    """Stream Hub-held bytes via the resolved storage backend (not hardcoded S3).

    Prefer a published, reachable object-store hostname and ``download-url`` for
    large weights. This path exists because a remote client cannot reach
    the compose/prod store (``seaweedfs``) across hosts when presigned URLs embed that
    hostname in SigV4.
    The Hub becomes the pipe for every byte — fine for ~100 MB, wrong for multi-GB.
    """
    if version.content_kind != "uploaded" or not version.storage_path:
        raise ValueError("content download requires content_kind=uploaded")
    key = version.storage_path
    backend = _backend_for_version(version)
    size, _etag = backend.stat_object(key)
    try:
        span = parse_bytes_range(range_header, size)
    except ValueError:
        raise
    if span is None:
        start, end = 0, size - 1 if size else 0
        length = size
        partial = False
    else:
        start, end = span
        length = end - start + 1 if size else 0
        partial = True
    chunks = backend.iter_object_chunks(key, chunk_size=chunk_size, offset=start, length=length if size else 0)
    filename = key.rsplit("/", 1)[-1] if key else None
    return StreamedContent(
        chunks=chunks,
        content_type=getattr(version, "content_type", None) or "application/octet-stream",
        content_length=length,
        total_size=size,
        start=start,
        end=end if size else 0,
        partial=partial,
        checksum_sha256=getattr(version, "checksum_sha256", None),
        filename=filename,
    )


async def presign_upload(
    version: Any,
    filename: str,
    *,
    asset_type: str,
    asset_id: str,
    ttl_seconds: int | None = None,
    replace: bool = False,
) -> PresignedUpload:
    _ensure_replaceable(version, replace=replace)
    key = object_key_for(asset_type, asset_id, str(version.id), filename)
    ttl = ttl_seconds or settings.content_presign_upload_ttl_seconds
    url = _backend_for_version(version).get_presigned_upload_url(
        key,
        expires_seconds=ttl,
    )
    # Stash pending key on the version without activating content yet.
    version.storage_path = key
    version.content_kind = "none"
    return PresignedUpload(upload_url=url, object_key=key, expires_seconds=ttl)


async def commit_presigned_upload(
    db: AsyncSession,
    version: Any,
    *,
    org_id: str | None,
    object_key: str | None = None,
    checksum_sha256: str | None = None,
    content_type: str | None = None,
    expected_size: int | None = None,
) -> ContentResult:
    key = object_key or version.storage_path
    if not key:
        raise ValueError("No pending object key to commit")
    try:
        size, _etag = _backend_for_version(version).stat_object(key)
    except FileNotFoundError as e:
        raise ValueError("Object not found; complete the PUT before commit") from e
    if expected_size is not None and size != expected_size:
        raise ValueError(f"Size mismatch: object={size}, expected={expected_size}")
    await ensure_storage_headroom(db, org_id, delta_bytes=size)
    result = ContentResult(
        content_kind="uploaded",
        storage_path=key,
        checksum_sha256=checksum_sha256,
        file_size=size,
        content_type=content_type or "application/octet-stream",
    )
    _apply_result(version, result)
    return result


async def verify(
    db: AsyncSession,
    version: Any,
    *,
    actor_user_id: str | None = None,
    asset_type: str = "model",
    asset_id: str | None = None,
    user: Any = None,
) -> VerificationResult:
    kind = version.content_kind or "none"
    result: VerificationResult
    if kind in {"none", "inline"}:
        result = VerificationResult(ok=True, content_kind=kind, detail="trivially valid")
    elif kind == "uploaded":
        result = await _verify_uploaded(version)
    elif kind == "external_uri":
        result = await _verify_external(version)
    elif kind == "artifact_ref":
        result = await _verify_artifact_ref(db, version, user=user)
    elif kind == "endpoint":
        result = await _verify_endpoint(version)
    else:
        result = VerificationResult(ok=False, content_kind=kind, detail=f"unknown kind {kind}")

    if result.ok and kind == "uploaded" and result.checksum_match:
        version.checksum_verified_at = datetime.now(timezone.utc)

    try:
        await record_audit_event(
            db,
            action="content.verify",
            resource_type=asset_type,
            resource_id=asset_id or getattr(version, "id", None),
            actor_user_id=actor_user_id,
            details={
                "version_id": str(getattr(version, "id", "")),
                "content_kind": kind,
                "ok": result.ok,
                "detail": result.detail,
            },
        )
    except Exception as e:  # noqa: BLE001 — verify must still return
        log.warning("Audit on content.verify failed: %s", e)
    return result


async def _verify_uploaded(version: Any) -> VerificationResult:
    key = version.storage_path
    if not key:
        return VerificationResult(ok=False, content_kind="uploaded", detail="missing storage_path")
    backend = _backend_for_version(version)
    try:
        size, etag = backend.stat_object(key)
    except FileNotFoundError:
        return VerificationResult(ok=False, content_kind="uploaded", detail="object missing")
    hasher = hashlib.sha256()
    for chunk in backend.iter_object_chunks(key):
        hasher.update(chunk)
    digest = hasher.hexdigest()
    expected = version.checksum_sha256
    match = None if not expected else digest == expected
    ok = match is not False
    detail = "checksum ok" if match else ("checksum mismatch" if match is False else "object present")
    return VerificationResult(
        ok=ok,
        content_kind="uploaded",
        detail=detail,
        etag=etag,
        content_length=size,
        checksum_sha256=digest,
        checksum_match=match,
    )


async def _verify_external(version: Any) -> VerificationResult:
    uri = version.external_uri or ""
    scheme = urlparse(uri).scheme.lower()
    if scheme not in {"http", "https"}:
        return VerificationResult(
            ok=True,
            content_kind="external_uri",
            detail=f"scheme {scheme} stored; reachability not probed",
        )
    try:
        resp = await fetch_validated_url(
            uri,
            method="HEAD",
            allowed_schemes={"http", "https"},
            allow_private=get_settings().url_guard_allow_private,
        )
        return VerificationResult(
            ok=resp.status_code < 400,
            content_kind="external_uri",
            detail=f"HEAD {resp.status_code}",
            http_status=resp.status_code,
            etag=resp.headers.get("etag"),
            content_length=int(resp.headers["content-length"])
            if resp.headers.get("content-length", "").isdigit()
            else None,
        )
    except Exception as e:  # noqa: BLE001 — recorded on result
        return VerificationResult(ok=False, content_kind="external_uri", detail=f"unreachable: {e}")


async def _verify_artifact_ref(
    db: AsyncSession,
    version: Any,
    *,
    user: Any = None,
) -> VerificationResult:
    aid = version.artifact_id
    if not aid:
        return VerificationResult(ok=False, content_kind="artifact_ref", detail="missing artifact_id")
    if user is None:
        art = await db.get(ArtifactAsset, aid)
    else:
        art = await _visible_artifact(db, aid, user, include_archived=True)
    if art is None:
        return VerificationResult(ok=False, content_kind="artifact_ref", detail="target missing")
    if art.archived_at is not None:
        return VerificationResult(ok=False, content_kind="artifact_ref", detail="target archived")
    return VerificationResult(ok=True, content_kind="artifact_ref", detail="target readable")


async def _verify_endpoint(version: Any) -> VerificationResult:
    url = version.endpoint_url or ""
    try:
        resp = await fetch_validated_url(
            url,
            method="HEAD",
            allowed_schemes={"http", "https"},
            allow_private=get_settings().url_guard_allow_private,
        )
        return VerificationResult(
            ok=resp.status_code < 500,
            content_kind="endpoint",
            detail=f"HEAD {resp.status_code}",
            http_status=resp.status_code,
        )
    except Exception as e:  # noqa: BLE001
        return VerificationResult(ok=False, content_kind="endpoint", detail=f"probe failed: {e}")


async def purge_version_objects(version: Any) -> None:
    if version.content_kind == "uploaded" and version.storage_path:
        _backend_for_version(version).remove_object(version.storage_path)


async def assert_purge_allowed(
    db: AsyncSession,
    *,
    organization_id: str | None,
    resource_type: str,
    resource_id: str,
) -> None:
    if not organization_id:
        return
    if await resource_has_active_legal_hold(db, organization_id, resource_type, resource_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "governance.legal_hold", "message": "Asset is under legal hold"},
        )


def new_pending_upload_token() -> str:
    return str(uuid.uuid4())
