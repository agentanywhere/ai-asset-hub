"""Organisation custody policy: hold bytes vs point at them.

Modes
=====

``custody``
    Hub stores the object bytes under the organisation's placed backend.
``reference``
    Hub records an ``external_uri`` (or endpoint) only; no bytes are stored.
``tiered`` (product default)
    Expanded by **asset type**, not by a size probe:

    * **Custody** for ``model``, ``dataset``, ``module``, ``artifact`` —
      these are the weight-bearing / residency-sensitive registry types.
    * **Reference** for ``prompt``, ``application``, ``tool`` — templates,
      endpoints, and thin metadata where a URI or endpoint is the natural form.

    Why asset type rather than a size threshold: many upstream URIs (``s3://``,
    ``hf://``, ``oci://``) do not expose a reliable ``Content-Length`` before
    transfer, so a size rule would be non-deterministic at ingest. Asset type
    is stable, obvious to operators, and matches what a residency statement
    is about.

Per-asset override
==================

Override is read from, in order:

1. Explicit ``custody_mode`` on the ingest request body.
2. ``version.custody_mode`` column (null means inherit the organisation setting).
3. ``version.metadata["custody_mode"]`` (or ``metadata_``) — legacy; migration
   ``035_version_custody_mode`` copies these into the column when present.
4. ``asset.governance_attestation["custody_mode"]`` when present (models).
5. Organisation ``default_custody_mode``, else ``settings.default_custody_mode``.

Values ``custody`` | ``reference`` | ``tiered`` are accepted; ``tiered`` is
expanded through the asset-type rule above.

Checksum signatures use the Hub Ed25519 identity in ``app.core.signing``
(never ``SECRET_KEY`` / HMAC). The compliance-pack key stays separate.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, Mapping
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.signing import sign_message, verify_message
from app.core.url_guard import UrlGuardError, validate_outbound_url
from app.models.artifact_asset import ArtifactAsset
from app.models.module_hub import ModuleAsset, ModuleVersion
from app.models.organization import Organization

log = logging.getLogger(__name__)

CustodyMode = Literal["custody", "reference", "tiered"]
EffectiveCustody = Literal["custody", "reference"]

CUSTODY_MODES: frozenset[str] = frozenset({"custody", "reference", "tiered"})

# Tiered expansion: weight-bearing types → custody; thin types → reference.
TIERED_CUSTODY_ASSET_TYPES: frozenset[str] = frozenset(
    {"model", "dataset", "module", "artifact"}
)
TIERED_REFERENCE_ASSET_TYPES: frozenset[str] = frozenset(
    {"prompt", "application", "tool"}
)

# Metadata namespace written onto version.metadata / metadata_.
CUSTODY_META_KEY = "custody"
CUSTODY_MODE_META_KEY = "custody_mode"


class CustodyError(Exception):
    """Base class for custody-policy failures with an actionable message."""


class CustodyModeError(CustodyError):
    """Unknown or unusable custody mode."""


class CustodyQuotaExceeded(CustodyError):
    """Organisation storage quota cannot accept this custody ingest."""

    def __init__(
        self,
        *,
        max_bytes: int,
        used_bytes: int,
        required_bytes: int,
        shortfall_bytes: int,
    ) -> None:
        self.max_bytes = max_bytes
        self.used_bytes = used_bytes
        self.required_bytes = required_bytes
        self.shortfall_bytes = shortfall_bytes
        super().__init__(
            "Organization artifact storage quota exceeded: "
            f"max={max_bytes} bytes, used={used_bytes} bytes, "
            f"required={required_bytes} bytes, shortfall={shortfall_bytes} bytes"
        )


@dataclass(frozen=True)
class CustodyDecision:
    """Result of resolving policy for one ingest."""

    effective: EffectiveCustody
    org_mode: CustodyMode
    override: CustodyMode | None
    asset_type: str
    reason: str


def normalize_custody_mode(raw: str | None, *, field: str = "custody_mode") -> CustodyMode:
    if raw is None or not str(raw).strip():
        raise CustodyModeError(f"{field} is required")
    value = str(raw).strip().lower()
    if value not in CUSTODY_MODES:
        raise CustodyModeError(
            f"Invalid {field}={raw!r}; expected one of {sorted(CUSTODY_MODES)}"
        )
    return value  # type: ignore[return-value]


def _singular_asset_type(asset_type: str) -> str:
    key = (asset_type or "").strip().lower()
    aliases = {
        "models": "model",
        "datasets": "dataset",
        "modules": "module",
        "artifacts": "artifact",
        "prompts": "prompt",
        "applications": "application",
        "tools": "tool",
    }
    return aliases.get(key, key)


def expand_tiered(asset_type: str) -> EffectiveCustody:
    """Apply the concrete tiered rule for ``asset_type``."""
    singular = _singular_asset_type(asset_type)
    if singular in TIERED_CUSTODY_ASSET_TYPES:
        return "custody"
    if singular in TIERED_REFERENCE_ASSET_TYPES:
        return "reference"
    # Unknown types default to reference (do not pull unexpected blobs).
    return "reference"


def _meta_dict(obj: Any) -> dict[str, Any]:
    if obj is None:
        return {}
    raw = getattr(obj, "metadata_", None)
    if raw is None:
        raw = getattr(obj, "metadata", None)
    if isinstance(raw, dict):
        return dict(raw)
    return {}


def _set_meta_dict(obj: Any, data: dict[str, Any]) -> None:
    if hasattr(obj, "metadata_"):
        obj.metadata_ = data
    elif hasattr(obj, "metadata"):
        obj.metadata = data


def apply_custody_mode_column(version: Any, mode: CustodyMode | None) -> None:
    """Persist a per-asset override onto ``version.custody_mode`` when present."""
    if version is None or not hasattr(version, "custody_mode"):
        return
    version.custody_mode = mode


def read_custody_override(
    *,
    request_mode: str | None = None,
    version: Any | None = None,
    asset: Any | None = None,
) -> CustodyMode | None:
    if request_mode is not None and str(request_mode).strip():
        return normalize_custody_mode(request_mode, field="custody_mode")
    col = getattr(version, "custody_mode", None) if version is not None else None
    if col is not None and str(col).strip():
        return normalize_custody_mode(str(col), field="custody_mode")
    ver_meta = _meta_dict(version)
    if ver_meta.get(CUSTODY_MODE_META_KEY):
        return normalize_custody_mode(
            str(ver_meta[CUSTODY_MODE_META_KEY]), field="metadata.custody_mode"
        )
    att = getattr(asset, "governance_attestation", None)
    if isinstance(att, dict) and att.get(CUSTODY_MODE_META_KEY):
        return normalize_custody_mode(
            str(att[CUSTODY_MODE_META_KEY]),
            field="governance_attestation.custody_mode",
        )
    return None


def resolve_custody_mode(
    *,
    org_mode: str | None,
    asset_type: str,
    override: CustodyMode | None = None,
    settings_default: str | None = None,
) -> CustodyDecision:
    """Resolve organisation + override + tiered expansion to custody|reference."""
    default = (settings_default or get_settings().default_custody_mode or "tiered").strip().lower()
    try:
        base = normalize_custody_mode(org_mode or default, field="default_custody_mode")
    except CustodyModeError:
        base = normalize_custody_mode(default, field="default_custody_mode")

    chosen: CustodyMode = override if override is not None else base
    if chosen == "tiered":
        effective = expand_tiered(asset_type)
        reason = (
            f"tiered→{effective} for asset_type={asset_type!r} "
            f"(weight-bearing types hold bytes; prompts/apps/tools stay references)"
        )
    else:
        effective = chosen  # type: ignore[assignment]
        reason = f"explicit mode={chosen}"

    return CustodyDecision(
        effective=effective,
        org_mode=base,
        override=override,
        asset_type=asset_type,
        reason=reason,
    )


def custody_object_key(asset_type: str, version_id: str) -> str:
    """Deterministic object key so retries never invent a second blob."""
    kind = (asset_type or "asset").strip().lower().rstrip("s") or "asset"
    vid = (version_id or "").strip() or "unknown"
    return f"custody/{kind}/{vid}/blob"


def get_version_custody_meta(version: Any) -> dict[str, Any]:
    meta = _meta_dict(version)
    block = meta.get(CUSTODY_META_KEY)
    return dict(block) if isinstance(block, dict) else {}


def update_version_custody_meta(version: Any, **fields: Any) -> dict[str, Any]:
    meta = _meta_dict(version)
    block = dict(meta.get(CUSTODY_META_KEY) or {})
    for key, value in fields.items():
        if value is None:
            block.pop(key, None)
        else:
            block[key] = value
    meta[CUSTODY_META_KEY] = block
    _set_meta_dict(version, meta)
    return block


def indicator_state(version: Any) -> dict[str, str]:
    """UI-facing custody indicator payload derived from content + metadata."""
    kind = (getattr(version, "content_kind", None) or "none").strip().lower()
    block = get_version_custody_meta(version)
    status = str(block.get("retrieval_status") or "").strip().lower()
    if status in {"pending", "downloading", "uploading"}:
        return {
            "state": "retrieving",
            "label": "Retrieving into Hub",
            "holds_bytes": "false",
        }
    if status == "failed":
        return {
            "state": "failed",
            "label": "Retrieval failed",
            "holds_bytes": "false",
        }
    if kind == "uploaded" or getattr(version, "storage_path", None):
        return {
            "state": "custody",
            "label": "Hub holds bytes",
            "holds_bytes": "true",
        }
    if kind in {"external_uri", "endpoint", "artifact_ref"}:
        return {
            "state": "reference",
            "label": "Reference only",
            "holds_bytes": "false",
        }
    mode = str(block.get("effective_mode") or "").strip().lower()
    if mode == "custody":
        return {
            "state": "custody",
            "label": "Hub holds bytes",
            "holds_bytes": "true",
        }
    if mode == "reference":
        return {
            "state": "reference",
            "label": "Reference only",
            "holds_bytes": "false",
        }
    return {
        "state": "none",
        "label": "No content",
        "holds_bytes": "false",
    }


async def sum_org_held_bytes(db: AsyncSession, organization_id: str) -> int:
    """Bytes the Hub already holds for quota projection.

    Includes the historical artifact + module sum and uploaded file sizes on
    model/dataset/prompt/application/tool versions scoped to the organisation.
    """
    from app.models.application_asset import ApplicationAsset, ApplicationVersion
    from app.models.dataset_asset import DatasetAsset, DatasetVersion
    from app.models.model_asset import ModelAsset, ModelVersion
    from app.models.prompt_asset import PromptAsset, PromptVersion
    from app.models.tool_asset import ToolAsset, ToolVersion

    total = 0
    art = await db.execute(
        select(func.coalesce(func.sum(ArtifactAsset.file_size), 0)).where(
            ArtifactAsset.organization_id == organization_id
        )
    )
    total += int(art.scalar() or 0)

    mod = await db.execute(
        select(func.coalesce(func.sum(ModuleVersion.file_size), 0))
        .select_from(ModuleVersion)
        .join(ModuleAsset, ModuleAsset.id == ModuleVersion.module_id)
        .where(ModuleAsset.organization_id == organization_id)
    )
    total += int(mod.scalar() or 0)

    version_joins: list[tuple[Any, Any, str]] = [
        (ModelVersion, ModelAsset, "model_id"),
        (DatasetVersion, DatasetAsset, "dataset_id"),
        (PromptVersion, PromptAsset, "prompt_id"),
        (ApplicationVersion, ApplicationAsset, "application_id"),
        (ToolVersion, ToolAsset, "tool_id"),
    ]
    for Ver, Asset, fk in version_joins:
        q = await db.execute(
            select(func.coalesce(func.sum(Ver.file_size), 0))
            .select_from(Ver)
            .join(Asset, getattr(Asset, "id") == getattr(Ver, fk))
            .where(
                Asset.organization_id == organization_id,
                Ver.content_kind == "uploaded",
            )
        )
        total += int(q.scalar() or 0)
    return total


async def ensure_custody_quota(
    db: AsyncSession,
    organization_id: str | None,
    *,
    required_bytes: int,
) -> None:
    """Refuse before any bytes move when the org would exceed its quota."""
    if not organization_id or required_bytes <= 0:
        return
    org = await db.get(Organization, organization_id)
    if org is None or org.max_artifact_storage_bytes is None:
        return
    max_b = int(org.max_artifact_storage_bytes)
    used = await sum_org_held_bytes(db, organization_id)
    projected = used + int(required_bytes)
    if projected > max_b:
        shortfall = projected - max_b
        raise CustodyQuotaExceeded(
            max_bytes=max_b,
            used_bytes=used,
            required_bytes=int(required_bytes),
            shortfall_bytes=shortfall,
        )


# Retrieval signs the digest of the file itself, so every request to a source asks
# for it uncompressed. A compressed response has the Content-Length of the
# compressed body, and its ranges count compressed bytes.
IDENTITY_ENCODING_HEADERS = {"Accept-Encoding": "identity"}


def response_content_encoding(headers: Mapping[str, str]) -> str | None:
    """The ``Content-Encoding`` a server applied anyway, or None for plain bytes."""
    encoding = (headers.get("content-encoding") or "").strip().lower()
    return None if encoding in {"", "identity"} else encoding


async def probe_uri_size(uri: str) -> int | None:
    """Best-effort size of the file via HEAD for http(s). None if unknown."""
    import httpx

    parsed = urlparse(uri.strip())
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        return None
    settings = get_settings()
    try:
        validate_outbound_url(
            uri,
            allowed_schemes={"http", "https"},
            allow_private=settings.url_guard_allow_private,
        )
    except UrlGuardError as e:
        raise CustodyError(f"Source URI rejected by URL guard: {e}") from e

    timeout = httpx.Timeout(30.0, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        try:
            response = await client.head(uri, headers=IDENTITY_ENCODING_HEADERS)
        except httpx.HTTPError as e:
            raise CustodyError(f"Could not probe source URI size: {e}") from e
        if response_content_encoding(response.headers):
            return None  # Content-Length is the compressed size, not the file's.
        raw = response.headers.get("content-length")
        if raw and raw.isdigit():
            return int(raw)
    return None


def sign_checksum(checksum_sha256: str) -> tuple[str, str]:
    """Return ``(signature_b64, signing_key_id)`` for a verified checksum.

    Signs ``sha256:<hex>`` with the Hub Ed25519 identity (``app.core.signing``).
    Does not use ``SECRET_KEY``, shared-secret digests, or the compliance-pack key.
    """
    message = f"sha256:{checksum_sha256}".encode("utf-8")
    try:
        return sign_message(message)
    except Exception as exc:
        raise CustodyError(
            f"Could not sign custody checksum with Hub Ed25519 identity: {exc}"
        ) from exc


def verify_checksum_signature(
    checksum_sha256: str,
    signature_b64: str,
    *,
    public_key_pem: str | None = None,
) -> bool:
    """Verify a custody checksum signature (optionally with an explicit public PEM)."""
    message = f"sha256:{checksum_sha256}".encode("utf-8")
    return verify_message(message, signature_b64, public_key_pem=public_key_pem)


@dataclass(frozen=True)
class UriIngestPlan:
    decision: CustodyDecision
    source_uri: str
    required_bytes: int | None
    object_key: str | None
    run_retrieval: bool


async def plan_uri_ingest(
    db: AsyncSession,
    *,
    organization_id: str | None,
    org: Organization | None,
    asset: Any,
    version: Any,
    uri: str,
    asset_type: str,
    request_mode: str | None = None,
    declared_size: int | None = None,
    checksum: str | None = None,
) -> UriIngestPlan:
    """Resolve policy and, for custody, enforce quota before any transfer."""
    override = read_custody_override(
        request_mode=request_mode, version=version, asset=asset
    )
    # Persist an explicit request override onto the column so operators can query
    # without parsing JSON metadata.
    if request_mode is not None and str(request_mode).strip():
        apply_custody_mode_column(version, override)
    org_mode = None
    if org is not None:
        org_mode = getattr(org, "default_custody_mode", None)
    decision = resolve_custody_mode(
        org_mode=org_mode,
        asset_type=asset_type,
        override=override,
    )

    if decision.effective == "reference":
        update_version_custody_meta(
            version,
            effective_mode="reference",
            org_mode=decision.org_mode,
            override=decision.override,
            reason=decision.reason,
            retrieval_status=None,
            source_uri=uri.strip(),
            error=None,
        )
        return UriIngestPlan(
            decision=decision,
            source_uri=uri.strip(),
            required_bytes=None,
            object_key=None,
            run_retrieval=False,
        )

    scheme = (urlparse(uri.strip()).scheme or "").lower()
    if scheme not in {"http", "https"}:
        # Custody intended, but the retrieval worker only fetches http(s).
        # Keep the URI as a pointer; do not invent a second storage semantics.
        update_version_custody_meta(
            version,
            effective_mode="custody",
            org_mode=decision.org_mode,
            override=decision.override,
            reason=decision.reason,
            retrieval_status="unsupported_scheme",
            source_uri=uri.strip(),
            error=f"scheme {scheme!r} is not fetchable by the retrieval worker",
        )
        return UriIngestPlan(
            decision=decision,
            source_uri=uri.strip(),
            required_bytes=None,
            object_key=None,
            run_retrieval=False,
        )

    # Custody path for http(s): know size before accepting.
    size = declared_size
    if size is None:
        size = await probe_uri_size(uri)
    if size is None:
        # Refuse silent unbounded pulls when a quota is configured.
        if org is not None and org.max_artifact_storage_bytes is not None:
            raise CustodyError(
                "Custody ingest requires a known object size (Content-Length or "
                "declared size) when max_artifact_storage_bytes is set, so quota "
                "can be enforced before any bytes move"
            )
        size = 0

    await ensure_custody_quota(
        db, organization_id or getattr(org, "id", None), required_bytes=int(size)
    )

    object_key = custody_object_key(asset_type, getattr(version, "id", ""))
    update_version_custody_meta(
        version,
        effective_mode="custody",
        org_mode=decision.org_mode,
        override=decision.override,
        reason=decision.reason,
        retrieval_status="pending",
        source_uri=uri.strip(),
        object_key=object_key,
        expected_size=int(size) if size else None,
        expected_sha256=(checksum.strip().lower() if checksum else None),
        bytes_received=0,
        error=None,
        signed_at=None,
        signature_b64=None,
        signing_key_id=None,
    )
    return UriIngestPlan(
        decision=decision,
        source_uri=uri.strip(),
        required_bytes=int(size) if size else None,
        object_key=object_key,
        run_retrieval=True,
    )


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}
