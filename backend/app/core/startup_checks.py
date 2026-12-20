"""Runtime configuration guards (Phase 0.1 / 0.2 / C2).

Refuse insecure production boots; name every offender in one error.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote, urlparse

from app.core.config import Settings
from app.core.env_placeholders import read_env_value

log = logging.getLogger(__name__)

DEFAULT_SECRET_KEY = "change-me-in-production-use-env-SECRET_KEY"
DEFAULT_ADMIN_PASSWORD = "admin-change-me"
DEFAULT_MINIO_USER = "minioadmin"
DEFAULT_MINIO_SECRET = "minioadmin"


def _cors_origin_list(settings: Settings) -> list[str]:
    return [o.strip() for o in (settings.cors_origins or "").split(",") if o.strip()]


def _object_store_credentials_in_use(settings: Settings) -> bool:
    """False only when the deployment stores content on the local filesystem.

    A ``DEFAULT_STORAGE_BACKEND=filesystem`` install runs no S3 store, so the
    unused ``MINIO_*`` defaults are not a reason to refuse to start.
    """
    return (settings.default_storage_backend or "").strip() != "filesystem"


def collect_insecure_defaults(settings: Settings) -> list[str]:
    """Return names of settings that still hold shipped insecure defaults."""
    offenders: list[str] = []
    if settings.secret_key == DEFAULT_SECRET_KEY:
        offenders.append("SECRET_KEY")
    if settings.admin_password == DEFAULT_ADMIN_PASSWORD:
        offenders.append("ADMIN_PASSWORD")
    if _object_store_credentials_in_use(settings):
        if settings.minio_access_key == DEFAULT_MINIO_USER:
            offenders.append("MINIO_ACCESS_KEY")
        if settings.minio_secret_key == DEFAULT_MINIO_SECRET:
            offenders.append("MINIO_SECRET_KEY")
    return offenders


def collect_cors_offenders(settings: Settings, *, allow_credentials: bool = True) -> list[str]:
    """Refuse wildcard CORS when credentials are enabled."""
    if not allow_credentials:
        return []
    origins = _cors_origin_list(settings)
    if any(o == "*" for o in origins):
        return ["CORS_ORIGINS"]
    return []


def collect_license_offenders(settings: Settings) -> list[str]:
    if settings.edition != "enterprise" or not settings.license_enforcement:
        return []
    # Check the *passed* settings object (not the process-global singleton).
    if not settings.license_jwt_secret or not settings.license_key:
        return ["LICENSE_KEY"]
    try:
        from jose import JWTError, jwt

        jwt.decode(
            settings.license_key.strip(),
            settings.license_jwt_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )
        return []
    except JWTError:
        return ["LICENSE_KEY"]


def collect_demo_offenders(settings: Settings) -> list[str]:
    """Refuse misconfigured demo mode (hard failure when demo_mode is true)."""
    if not settings.demo_mode:
        return []
    offenders: list[str] = []
    email = (settings.demo_email or "").strip()
    password = settings.demo_password
    if not email:
        offenders.append("DEMO_EMAIL")
    if not password:
        offenders.append("DEMO_PASSWORD")
    admin = (settings.admin_email or "").strip().lower()
    if email and admin and email.lower() == admin:
        offenders.append("DEMO_EMAIL")
    return offenders


def _url_host_is_loopback(url: str | None) -> bool:
    """True when URL is empty or its host is localhost / loopback."""
    raw = (url or "").strip()
    if not raw:
        return True
    try:
        host = (urlparse(raw).hostname or "").lower()
    except Exception:
        return False
    if not host:
        return True
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")


def deployment_looks_like_production(settings: Settings) -> bool:
    """True when the deployment's own public identity is not a local/dev loopback.

    Judgement uses ``frontend_base_url`` and ``api_public_url`` (deployment
    identity), not ``edition``. A customer's enterprise demo instance on
    loopback URLs remains eligible to publish demo credentials; a production
    host with DEMO_MODE left on does not.
    """
    fe = (settings.frontend_base_url or "").strip()
    api = (settings.api_public_url or "").strip()
    if fe and not _url_host_is_loopback(fe):
        return True
    if api and not _url_host_is_loopback(api):
        return True
    return False


def demo_credentials_for_public_edition(settings: Settings) -> dict[str, str] | None:
    """Credentials for GET /edition, or None when disabled or refused.

    DEMO_MODE alone is not enough: production-shaped deployments refuse
    publication even when the flag and secrets are set (S4).
    """
    if not settings.demo_mode:
        return None
    email = (settings.demo_email or "").strip()
    password = settings.demo_password
    if not email or not password:
        return None
    if deployment_looks_like_production(settings):
        return None
    return {"email": email, "password": password}


def warn_demo_credentials_publication(settings: Settings) -> None:
    """Log WARNING whenever demo_mode is true (published or refused)."""
    if not settings.demo_mode:
        return
    fe = (settings.frontend_base_url or "").strip() or "(unset)"
    api = (settings.api_public_url or "").strip() or "(unset)"
    if deployment_looks_like_production(settings):
        log.warning(
            "DEMO_MODE is enabled but demo_credentials will NOT be published on "
            "GET /api/v1/edition: deployment looks like production "
            "(frontend_base_url=%s api_public_url=%s). Unset DEMO_MODE on "
            "production hosts holding real data.",
            fe,
            api,
        )
    else:
        log.warning(
            "DEMO_MODE is enabled; demo_credentials ARE published on "
            "GET /api/v1/edition for unauthenticated callers "
            "(frontend_base_url=%s api_public_url=%s).",
            fe,
            api,
        )


def _database_url_password(database_url: str | None) -> str | None:
    if not database_url:
        return None
    try:
        parsed = urlparse(database_url)
        if parsed.password is None:
            return None
        return unquote(parsed.password)
    except Exception:
        return None


def collect_placeholder_secrets(settings: Settings) -> list[str]:
    """Return names of secrets beginning CHANGE_ME (case-insensitive).

    These are enforcing offenders outside debug, testing, and the existing
    ALLOW_INSECURE_DEFAULTS local-development escape hatch.
    """
    candidates: list[tuple[str, str | None]] = [
        ("SECRET_KEY", settings.secret_key),
        ("ADMIN_PASSWORD", settings.admin_password),
    ]
    if _object_store_credentials_in_use(settings):
        candidates += [
            ("MINIO_ACCESS_KEY", settings.minio_access_key),
            ("MINIO_SECRET_KEY", settings.minio_secret_key),
        ]
    offenders: list[str] = []
    for name, value in candidates:
        if value is None:
            continue
        if str(value).strip().upper().startswith("CHANGE_ME"):
            offenders.append(name)

    pg_candidates: list[str] = []
    if settings.postgres_password:
        pg_candidates.append(settings.postgres_password)
    url_pw = _database_url_password(settings.database_url)
    if url_pw:
        pg_candidates.append(url_pw)
    if any(str(v).strip().upper().startswith("CHANGE_ME") for v in pg_candidates):
        offenders.append("POSTGRES_PASSWORD")
    return offenders


def format_offender_message(offenders: Iterable[str]) -> str:
    names = ", ".join(sorted(set(offenders)))
    return (
        f"Refusing to start with insecure or incomplete configuration: {names}. "
        "Set production values via environment variables, or set "
        "ALLOW_INSECURE_DEFAULTS=true only for local development."
    )


def assert_hub_signing_keystore_writable(settings: Settings) -> None:
    """Fail early when a generated signing key cannot be persisted.

    Skipped when both env key material values are configured (no file write needed),
    or when ``settings.testing`` is true (unit/integration harness).
    """
    if settings.testing:
        return

    sk = read_env_value(settings.hub_signing_key_b64url)
    pk = read_env_value(settings.hub_public_key_b64url)
    if sk and pk:
        return

    raw = read_env_value(settings.hub_signing_key_path) or ".aihub/hub_signing_ed25519.pem"
    path = Path(raw).expanduser()
    parent = path.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        probe = parent / ".hub_signing_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        uid = os.getuid()
        raise RuntimeError(
            f"Hub signing keystore directory {parent} is not writable by uid={uid} "
            f"({exc}). When HUB_SIGNING_KEY_B64URL / HUB_PUBLIC_KEY_B64URL are unset "
            f"the API must persist a generated key. A Docker named volume mounted over "
            f"/app/.aihub that was created root-owned will cause this — see "
            f"docs/DOCKER.md (correct or recreate the volume on the host)."
        ) from exc


FILESYSTEM_TEMP_MIN_AGE_SECONDS = 60 * 60


def collect_storage_configuration_errors(settings: Settings) -> list[str]:
    """Return one message per problem with the local-filesystem storage settings.

    Only the filesystem backend is checked here, and only when it is selected
    (``DEFAULT_STORAGE_BACKEND=filesystem``) or ``FILESYSTEM_ROOT`` is set, so an
    S3 or Azure deployment is unaffected.
    """
    backend = (settings.default_storage_backend or "").strip()
    root = (settings.filesystem_root or "").strip()
    if backend != "filesystem" and not root:
        return []
    errors: list[str] = []
    if not root:
        errors.append(
            "DEFAULT_STORAGE_BACKEND=filesystem needs FILESYSTEM_ROOT, an absolute directory on a persistent volume"
        )
    elif not os.path.isabs(root):
        errors.append(f"FILESYSTEM_ROOT must be an absolute path (got {root!r})")
    elif os.path.realpath(root) == os.path.sep:
        errors.append("FILESYSTEM_ROOT must not be the filesystem root '/'")
    if settings.filesystem_min_free_bytes < 0:
        errors.append("FILESYSTEM_MIN_FREE_BYTES must be zero or more")
    if settings.filesystem_temp_max_age_seconds < FILESYSTEM_TEMP_MIN_AGE_SECONDS:
        errors.append(
            f"FILESYSTEM_TEMP_MAX_AGE_SECONDS must be at least {FILESYSTEM_TEMP_MIN_AGE_SECONDS} "
            "so an upload still in progress is never collected"
        )
    return errors


def assert_storage_configuration(settings: Settings) -> None:
    """Refuse to start with unusable filesystem storage settings (debug or not)."""
    errors = collect_storage_configuration_errors(settings)
    if errors:
        raise RuntimeError("Refusing to start: invalid storage configuration: " + "; ".join(errors))


def validate_runtime_configuration(
    settings: Settings,
    *,
    allow_credentials: bool = True,
) -> None:
    """
    Call from FastAPI lifespan before any other startup work.

    When ``settings.debug`` is False (and ``allow_insecure_defaults`` is False),
    raise RuntimeError naming every offending variable at once.
    """
    assert_hub_signing_keystore_writable(settings)
    assert_storage_configuration(settings)

    offenders = (
        collect_insecure_defaults(settings)
        + collect_cors_offenders(settings, allow_credentials=allow_credentials)
        + collect_license_offenders(settings)
        + collect_demo_offenders(settings)
        + collect_placeholder_secrets(settings)
    )

    if offenders:
        message = format_offender_message(offenders)

        if settings.debug or settings.allow_insecure_defaults or settings.testing:
            log.warning(
                "Insecure configuration allowed (debug=%s allow_insecure_defaults=%s testing=%s): %s",
                settings.debug,
                settings.allow_insecure_defaults,
                settings.testing,
                ", ".join(sorted(set(offenders))),
            )
        else:
            raise RuntimeError(message)

    # Always surface DEMO_MODE publication state (S4). Silence is how a working
    # password reached unauthenticated callers on production-shaped hosts.
    warn_demo_credentials_publication(settings)
