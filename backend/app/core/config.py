"""Application configuration - env-based, Docker-friendly."""
import json
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings

from app.core.env_placeholders import strip_absent_env_tokens

Edition = Literal["community", "enterprise"]
TenantIsolationMode = Literal["off", "organization", "single_tenant", "project"]


class Settings(BaseSettings):
    app_name: str = "Enterprise AI Hub"
    # Product version surfaced on GET /api/v1/edition and OpenAPI. Injected at image
    # build (Dockerfile ARG/ENV APP_VERSION). Default "dev" so an untagged or local
    # boot never displays a plausible-looking but stale literal.
    app_version: str = "dev"
    debug: bool = False
    testing: bool = False

    # Demo catalogue (finance-risk-model, …). Off by default so production boots stay empty.
    # Dev compose sets SEED_DEMO=true. Admin may still call POST /api/v1/demo/seed.
    seed_demo: bool = False
    # Escape hatch for local boots with shipped defaults when debug=false.
    # Logged at WARNING. Never set in production.
    allow_insecure_defaults: bool = False
    # Allow RFC1918 / Docker-network destinations for outbound webhooks and IdP
    # metadata fetches. Required for the isolated test stack; keep false in prod.
    url_guard_allow_private: bool = False

    # Edition: community (OSS) vs enterprise (commercial). Gates commercial-only features.
    edition: Edition = "community"

    # Optional commercial activation JWT (HS256), independent of EDITION.
    # When license_enforcement is true, require_enterprise() rejects if missing/invalid/expired.
    license_key: str | None = None
    license_jwt_secret: str | None = None
    license_enforcement: bool = False

    # Tenant isolation (Enterprise + org assignment). "off" = no row-level org filter.
    # "organization" = users see only assets in their organization_id (admins bypass if tenant_admin_bypass).
    # "project" = same org boundary plus optional project_id scoping via user_project_memberships (admins see all).
    # "single_tenant" = entire deployment scoped to default_tenant_organization_id (+ legacy null org rows).
    tenant_isolation_mode: TenantIsolationMode = "off"
    default_tenant_organization_id: str | None = None
    tenant_admin_bypass: bool = True

    # API
    api_v1_prefix: str = "/api/v1"

    # Database
    database_url: str = "postgresql+asyncpg://aihub:aihub@db:5432/aihub"

    # S3-compatible object store. The MINIO_* names are historical; any S3 API
    # works (the supplied Compose files and Helm chart run SeaweedFS).
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "aihub"
    minio_secure: bool = False
    # When True and an organization has kms_key_reference, PUT uses SSE-KMS (S3/MinIO with KMS configured).
    minio_sse_kms_enabled: bool = False
    # Optional separate secret for compliance bundle manifest HMAC (defaults to SECRET_KEY).
    compliance_manifest_hmac_secret: str | None = None
    # Optional Ed25519 PEM private key for compliance-pack manifest signing (v3 bundles).
    compliance_pack_ed25519_private_key_pem: str | None = None
    # When set, PEM is read from this path (overrides inline PEM when both are set).
    compliance_pack_ed25519_private_key_path: str | None = None
    # Optional key identifier embedded in manifest.signature.asymmetric.json (audit / rotation).
    compliance_pack_signing_key_id: str | None = None

    # Redis
    redis_url: str = "redis://redis:6379/0"

    # CORS — `CORS_ORIGINS` as comma-separated URLs (Docker-friendly) or a JSON array string.
    # Stored as str so env does not require strict JSON for `list[str]` (which caused SettingsError).
    cors_origins: str = Field(
        default="http://localhost:9000,http://frontend:9000",
        description="Comma-separated origins or JSON array of strings",
    )

    @model_validator(mode="before")
    @classmethod
    def _strip_azure_placeholders(cls, data: Any) -> Any:
        """Treat empty / ``$(NAME)`` env values as unset so defaults apply.

        Required settings without a usable default refuse construction — see
        ``app.core.env_placeholders.REQUIRED_SETTINGS_REFUSE_ABSENT``.
        """
        if not isinstance(data, dict):
            return data
        return strip_absent_env_tokens(data, field_names=set(cls.model_fields))

    @field_validator("cors_origins", mode="after")
    @classmethod
    def _normalize_cors_origins(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            return "http://localhost:9000,http://frontend:9000"
        if s.startswith("["):
            try:
                parsed = json.loads(s)
            except json.JSONDecodeError:
                return s
            if isinstance(parsed, list):
                return ",".join(str(x).strip() for x in parsed if str(x).strip())
        return s

    # Auth (production RBAC)
    secret_key: str = "change-me-in-production-use-env-SECRET_KEY"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    api_key_prefix: str = "ahub_"  # API keys look like ahub_xxxx
    bcrypt_rounds: int = 12
    # Default admin (set ADMIN_EMAIL and ADMIN_PASSWORD in production)
    admin_email: str = "admin@localhost"
    admin_password: str = "admin-change-me"

    # Semantic search (C2): optional OpenAI API key for embeddings
    openai_api_key: str | None = None

    # Public API base (for OIDC redirect_uri); e.g. http://localhost:9001
    api_public_url: str = "http://localhost:9001"

    # Optional module governance webhook (POST JSON; see app.core.webhook)
    module_webhook_url: str | None = None
    module_webhook_secret: str | None = None

    # Evaluation run webhook (evaluation_run.created / evaluation_run.updated)
    eval_webhook_url: str | None = None
    eval_webhook_secret: str | None = None

    # Product analytics webhooks (approvals, quota pressure, 403 bursts) — distinct from Alertmanager/PagerDuty.
    product_notifications_webhook_url: str | None = None
    product_notifications_webhook_secret: str | None = None
    product_notification_budget_warn_ratio: float = 0.85
    product_notification_budget_warn_cooldown_seconds: float = 86400.0
    product_notification_quota_warn_ratio: float = 0.9
    product_notification_quota_warn_cooldown_seconds: float = 86400.0
    product_notification_403_window_seconds: int = 300
    product_notification_403_threshold: int = 25
    product_notification_403_cooldown_seconds: int = 900

    # Prometheus HTTP metrics at /metrics (see prometheus_fastapi_instrumentator)
    prometheus_metrics_enabled: bool = False
    # Bearer token required for GET /metrics when metrics are enabled. Empty = refuse all.
    metrics_token: str | None = None

    # Rate limits (Phase 0.4). Windows are fixed in code (login=1m, password flows=1h).
    rate_limit_login_per_account: int = 5
    rate_limit_login_per_ip: int = 20
    rate_limit_forgot_per_account: int = 3
    rate_limit_forgot_per_ip: int = 10
    rate_limit_reset_per_ip: int = 5
    rate_limit_change_password_per_user: int = 10
    rate_limit_scim_per_token: int = 120
    rate_limit_authenticated_per_principal: int = 600
    # Reverse proxies whose X-Forwarded-For is believed, as comma-separated IPs or
    # CIDRs (e.g. "10.0.0.0/8,192.168.1.10"). Empty (default) = trust no forwarded
    # header and rate-limit on the socket peer address. When the peer is trusted,
    # the header is read from the right and the first untrusted hop is the client.
    trusted_proxies: str = ""

    # Content service (Phase 2)
    # Files at or above this size should use presigned direct upload (UI/SDK).
    content_direct_upload_threshold_bytes: int = 64 * 1024 * 1024
    content_presign_download_ttl_seconds: int = 15 * 60
    content_presign_upload_ttl_seconds: int = 15 * 60
    # Streaming multipart part size for put_object of unknown/large streams.
    content_upload_part_size_bytes: int = 8 * 1024 * 1024
    # Allow file:// as an external_uri scheme (air-gapped installs only).
    content_allow_file_uri: bool = False

    # Alertmanager receives POST JSON arrays of alerts; wire from Prometheus or manual tests (admin UI).
    alertmanager_webhook_url: str | None = None
    # PagerDuty Events API v2 routing key (integration key); POST /observability/notifications/test uses it.
    pagerduty_integration_key: str | None = None
    pagerduty_events_api_url: str = "https://events.pagerduty.com/v2/enqueue"

    # OpenTelemetry: set OTEL_EXPORTER_OTLP_ENDPOINT (and optional OTEL_SERVICE_NAME) to export traces

    # Catalog mirror scheduler: poll for IntegrationSource.extra_config.sync_schedule_minutes (>=5).
    # Alternatively call POST /enterprise/integration-sources/process-schedules from cron/K8s CronJob.
    integration_scheduler_enabled: bool = False
    integration_scheduler_tick_seconds: int = 60

    # Outbound fan-out: max concurrent HTTP/registry operations per request (inline mode).
    outbound_fanout_max_concurrency: int = 8
    # Optional RQ (Redis Queue): set true and run `rq worker <OUTBOUND_RQ_QUEUE_NAME> --url $REDIS_URL`
    outbound_rq_enabled: bool = False
    outbound_rq_queue_name: str = "hub_outbound"
    outbound_rq_job_timeout_seconds: int = 900

    # Enterprise OIDC (only active routes when EDITION=enterprise and issuer set)
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    oidc_callback_path: str = "/api/v1/auth/oidc/callback"
    # If true, first successful OIDC login creates a user (viewer) when email is new
    oidc_provision: bool = False
    # JIT org provisioning: if true and user domain (email suffix) matches an org slug, auto-assign to that org
    # Otherwise uses first org (legacy). E.g., user@acme.com → looks up org with slug 'acme'
    oidc_domain_org_mapping_enabled: bool = False
    # Browser redirect after successful OIDC (Next.js)
    frontend_base_url: str = "http://localhost:9000"

    # Login UI (`GET /edition` login_branding): optional product title/tagline and SSO button label
    login_product_name: str | None = None
    login_tagline: str | None = None
    sso_button_label: str = "Sign in with SSO"

    # Demo credentials (Phase C2). When true, gates both the edition payload's
    # demo_credentials field and provisioning of a distinct viewer-role demo account.
    # Off by default so production never publishes credentials without an explicit opt-in.
    demo_mode: bool = False
    demo_email: str | None = None
    demo_password: str | None = None
    # One-shot: when true, ensure_admin_user resets the existing admin password from
    # ADMIN_PASSWORD and logs at WARNING. Remove from the environment immediately after.
    # ADMIN_PASSWORD is otherwise bootstrap-only (creates the admin when missing; inert later).
    admin_password_reset: bool = False
    # Optional mirror of POSTGRES_PASSWORD for placeholder-secret warnings (compose often
    # embeds the value only in DATABASE_URL).
    postgres_password: str | None = None

    # Enterprise SAML 2.0 SP (requires EDITION=enterprise). IdP from metadata URL or local XML path.
    # Register ACS URL with IdP: {API_PUBLIC_URL}/api/v1/auth/saml/acs
    saml_idp_metadata_url: str | None = None
    saml_idp_metadata_path: str | None = None
    # Optional override; default is {API_PUBLIC_URL}/api/v1/auth/saml/metadata
    saml_sp_entity_id: str | None = None
    # Comma-separated SAML attribute Name values to resolve email (first match wins), then NameID
    saml_email_attribute_keys: str = (
        "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress,"
        "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name,"
        "email,mail,EmailAddress"
    )
    # JIT provision viewer + optional first org (same semantics as OIDC_PROVISION)
    saml_provision: bool = False
    # When IdP metadata aggregates multiple EntityDescriptors, pin the IdP entityID to import
    saml_metadata_entity_id: str | None = None

    # SIEM: optional UDP syslog host:port (e.g. 127.0.0.1:514). Emits CEF lines for each audit event.
    audit_syslog_host: str | None = None
    audit_syslog_port: int = 514
    audit_cef_device_vendor: str = "ShepHertz"
    audit_cef_device_product: str = "AIAssetHub"
    audit_cef_device_version: str = "1.0"

    # Optional SMTP (password reset and future notifications)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    smtp_use_ssl: bool = False
    email_from: str | None = None

    # Password reset tokens (email link); debug flag returns reset URL in API JSON for local dev only
    password_reset_token_ttl_minutes: int = 60
    password_reset_return_link_debug: bool = False

    # Storage placement (Wave 0 / E2). Default name matches today's MinIO/S3 path (A1 → S3Backend).
    default_storage_backend: str = "s3"

    # Azure Blob (A2). Unset = not configured; boot behaviour unchanged without these env vars.
    azure_blob_account_name: str | None = None
    azure_blob_container: str | None = None
    # Reference only (env var name or key-vault URI), never a CHANGE_ME placeholder secret.
    azure_blob_credential_reference: str | None = None
    azure_blob_customer_managed_keys_enabled: bool = False

    # Local-filesystem object storage (opt-in: DEFAULT_STORAGE_BACKEND=filesystem).
    # Unset = not configured. Single node only; see docs/explanation/filesystem-backend.md.
    filesystem_root: str | None = None
    # A write of known size is refused when it would leave less free space than this.
    filesystem_min_free_bytes: int = 512 * 1024 * 1024
    # Abandoned temporary upload files older than this are removed when the API starts.
    filesystem_temp_max_age_seconds: int = 24 * 60 * 60

    # Custody (A3). Mirrors organizations.default_custody_mode.
    default_custody_mode: str = "tiered"

    # Hub Ed25519 signing identity (R3). Prefer env keys in production; otherwise a
    # key is generated once and written to hub_signing_key_path so later boots
    # reuse the same identity.
    hub_signing_key_b64url: str | None = None
    hub_public_key_b64url: str | None = None
    hub_signing_kid: str | None = None
    hub_signing_key_path: str = ".aihub/hub_signing_ed25519.pem"

    # Retrieval worker (A3). Defaults mirror today's single-stream download (no parallel pulls, 8 MiB chunks, no auto-retry).
    retrieval_worker_concurrency: int = 1
    retrieval_worker_chunk_size_bytes: int = 8 * 1024 * 1024
    retrieval_worker_retry_limit: int = 0

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
