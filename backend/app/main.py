"""
Enterprise AI Hub - FastAPI application.
Docker-friendly; use env vars for config.
"""
import hashlib
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import logging
import os

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.commercial_plugin import (
    activate_commercial_plugin,
    commercial_license_status,
    start_commercial_services,
    stop_commercial_services,
)
from app.core.commercial_routes import (
    register_commercial_route_stubs,
    registered_route_pairs,
)
from app.core.email_util import smtp_is_configured
from app.core.database import init_db, engine, get_db
from app.core.unit_of_work import CommitBeforeResponseRoute
from app.core.tenancy import catalog_asset_scope, tenant_isolation_enabled
from app.core.catalog_access import catalog_access_predicate
from app.core.rate_limit import check_rate_limit, principal_rule
from app.core.startup_checks import demo_credentials_for_public_edition, validate_runtime_configuration
from app.core.storage import ensure_bucket
from app.core.storage.base import StorageError, StorageInsufficientSpaceError, StorageInvalidKeyError
from app.seed import ensure_admin_user, ensure_demo_user, seed_demo_assets, seed_demo_data
from app.models import (
    ModelAsset,
    PromptAsset,
    DatasetAsset,
    ApplicationAsset,
    ToolAsset,
    ArtifactAsset,
    ModuleAsset,
)
from app.api import (
    models_api,
    prompts_api,
    datasets_api,
    search_api,
    auth_api,
    artifacts_api,
    applications_api,
    tools_api,
    saved_searches_api,
    embed_api,
    analytics_api,
    modules_api,
    audit_api,
    discovery_api,
    lineage_api,
    admin_api,
    storage_filesystem_api,
)
from app.core.security import get_current_user, require_roles
from app.models import User, Role

log = logging.getLogger(__name__)
EDITION_HEADER = "X-AIHub-Edition"


class EditionHeaderMiddleware(BaseHTTPMiddleware):
    """Identify the serving edition on every response for operators and proxies."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers[EDITION_HEADER] = settings.edition
        return response


class ProductSignalsMiddleware(BaseHTTPMiddleware):
    """Best-effort product webhook when many 403s occur from the same client bucket."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if response.status_code == 403:
            from app.core.product_notifications import record_forbidden_spike

            record_forbidden_spike(request)
        return response


class MetricsAuthenticationMiddleware(BaseHTTPMiddleware):
    """Require the configured bearer token for Prometheus metrics."""

    async def dispatch(self, request, call_next):
        if settings.prometheus_metrics_enabled and request.url.path == "/metrics":
            expected = (settings.metrics_token or "").strip()
            authorization = request.headers.get("authorization") or ""
            scheme, _, supplied = authorization.partition(" ")
            authenticated = bool(
                expected
                and scheme.lower() == "bearer"
                and supplied
                and secrets.compare_digest(supplied.strip(), expected)
            )
            if not authenticated:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Valid metrics bearer token required"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
        return await call_next(request)


class AuthenticatedPrincipalRateLimitMiddleware(BaseHTTPMiddleware):
    """Apply the shared API limit to requests carrying user credentials."""

    _EXEMPT_PATHS = {
        "/api/docs",
        "/api/redoc",
        "/openapi.json",
        "/metrics",
        "/.well-known/hub-keys",
    }

    async def dispatch(self, request, call_next):
        path = request.url.path
        auth_prefix = f"{settings.api_v1_prefix}/auth"
        auth_exempt = (
            path in {
                f"{auth_prefix}/login",
                f"{auth_prefix}/forgot-password",
                f"{auth_prefix}/reset-password",
            }
            or path.startswith(f"{auth_prefix}/oidc/")
            or path.startswith(f"{auth_prefix}/saml/")
        )
        if (
            path in self._EXEMPT_PATHS
            or path.startswith("/api/health")
            or auth_exempt
        ):
            return await call_next(request)

        authorization = request.headers.get("authorization") or ""
        scheme, _, bearer = authorization.partition(" ")
        credential = bearer.strip() if scheme.lower() == "bearer" else ""
        if not credential:
            credential = request.cookies.get("auth_token") or ""
        if credential:
            fingerprint = hashlib.sha256(credential.encode("utf-8")).hexdigest()
            try:
                await check_rate_limit(principal_rule(fingerprint))
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                    headers=exc.headers,
                )
        return await call_next(request)


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_runtime_configuration(settings)
    # Docker/production: schema comes from Alembic (docker-entrypoint.sh). Calling create_all here
    # caused duplicate-table migration failures when the PG volume had tables but no alembic_version.
    if settings.testing:
        await init_db()
    if not settings.testing:
        ensure_bucket()
    await ensure_admin_user()
    await ensure_demo_user()
    if settings.seed_demo:
        await seed_demo_assets()

    await start_commercial_services()

    yield

    await stop_commercial_services()
    await engine.dispose()


app = FastAPI(
    title="AI Asset Hub",
    description="Central platform to store, catalog, govern and discover AI assets (models, datasets, prompts, applications, tools, artifacts).",
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)


@app.exception_handler(Exception)
async def unhandled_exception_response(_: Request, exc: Exception):
    """Return a non-leaking JSON 500 that retains deployment identity."""
    log.error(
        "Unhandled API exception",
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
        headers={EDITION_HEADER: settings.edition},
    )


@app.exception_handler(StorageInvalidKeyError)
async def storage_invalid_key_response(_: Request, exc: StorageInvalidKeyError):
    """An object key the storage backend refuses (for example a ``..`` file name)."""
    log.warning("Refused object key: %s", exc)
    return JSONResponse(
        status_code=400,
        content={"detail": {"code": "storage.invalid_key", "detail": str(exc)}},
        headers={EDITION_HEADER: settings.edition},
    )


@app.exception_handler(StorageInsufficientSpaceError)
async def storage_insufficient_space_response(_: Request, exc: StorageInsufficientSpaceError):
    """The storage volume is full or would drop below its configured reserve."""
    log.error("Storage write refused for lack of space: %s", exc)
    return JSONResponse(
        status_code=507,
        content={
            "detail": {
                "code": "storage.insufficient_space",
                "detail": "The storage volume does not have room for this write",
            }
        },
        headers={EDITION_HEADER: settings.edition},
    )


_base_openapi = app.openapi


def openapi_with_edition():
    """Add the deployment edition as an OpenAPI info extension."""
    schema = _base_openapi()
    schema.setdefault("info", {})["x-aihub-edition"] = settings.edition
    return schema


app.openapi = openapi_with_edition

# Routes declared straight on the app (demo seed, health/ready, dashboard stats) do not
# come from an APIRouter, so they need the route class set here. Must precede the
# decorators below, which build their handlers at import time.
app.router.route_class = CommitBeforeResponseRoute

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[EDITION_HEADER],
)
app.add_middleware(ProductSignalsMiddleware)
app.add_middleware(AuthenticatedPrincipalRateLimitMiddleware)
app.add_middleware(MetricsAuthenticationMiddleware)
app.add_middleware(EditionHeaderMiddleware)

app.include_router(auth_api.router, prefix=settings.api_v1_prefix)
app.include_router(models_api.router, prefix=settings.api_v1_prefix)
app.include_router(prompts_api.router, prefix=settings.api_v1_prefix)
app.include_router(datasets_api.router, prefix=settings.api_v1_prefix)
app.include_router(search_api.router, prefix=settings.api_v1_prefix)
app.include_router(applications_api.router, prefix=settings.api_v1_prefix)
app.include_router(tools_api.router, prefix=settings.api_v1_prefix)
app.include_router(artifacts_api.router, prefix=settings.api_v1_prefix)
app.include_router(saved_searches_api.router, prefix=settings.api_v1_prefix)
app.include_router(embed_api.router, prefix=settings.api_v1_prefix)
app.include_router(analytics_api.router, prefix=settings.api_v1_prefix)
app.include_router(modules_api.router, prefix=settings.api_v1_prefix)
app.include_router(audit_api.router, prefix=settings.api_v1_prefix)
app.include_router(discovery_api.router, prefix=settings.api_v1_prefix)
app.include_router(lineage_api.router, prefix=settings.api_v1_prefix)
app.include_router(admin_api.router, prefix=settings.api_v1_prefix)
app.include_router(storage_filesystem_api.router, prefix=settings.api_v1_prefix)
_core_route_pairs = registered_route_pairs(app)
activate_commercial_plugin(app, prefix=settings.api_v1_prefix)
_commercial_plugin_route_pairs = registered_route_pairs(app).difference(_core_route_pairs)
register_commercial_route_stubs(
    app,
    claimed_routes=_commercial_plugin_route_pairs,
)


def _setup_observability_stack(application: FastAPI) -> None:
    log = logging.getLogger(__name__)
    if settings.prometheus_metrics_enabled:
        try:
            from prometheus_fastapi_instrumentator import Instrumentator

            Instrumentator().instrument(application).expose(
                application, endpoint="/metrics", include_in_schema=False
            )
        except Exception as e:
            log.warning("Prometheus instrumentation failed: %s", e)
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        try:
            from opentelemetry import trace
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            service_name = os.getenv("OTEL_SERVICE_NAME", "ai-hub-api")
            provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
            trace.set_tracer_provider(provider)
            FastAPIInstrumentor.instrument_app(application)
        except Exception as e:
            log.warning("OpenTelemetry setup skipped: %s", e)


_setup_observability_stack(app)


@app.post("/api/v1/demo/seed")
async def demo_seed(
    _: User = require_roles(Role.ADMIN),
):
    """Force-run demo seed (idempotent). Admin only."""
    await seed_demo_data()
    return {"status": "ok", "message": "Demo data ensured."}


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "ai-hub-api",
        "version": settings.app_version,
        "edition": settings.edition,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/.well-known/hub-keys")
async def hub_keys_well_known():
    """Public Ed25519 verification keys for custody receipts.

    Unauthenticated JSON at ``/.well-known/hub-keys``. The document lists
    this Hub's signing keys so a third party can check a custody receipt
    without calling a privileged API. The frontend reverse-proxy exposes the
    same path on the public origin; operator-managed proxies may do likewise.
    """
    from app.core.signing import SigningError, well_known_hub_keys_document

    issuer = (settings.frontend_base_url or "").strip() or "http://localhost:9000"
    try:
        body = well_known_hub_keys_document(issuer=issuer)
    except SigningError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "error": "key-load-failed",
                "message": (
                    "Public key endpoint is temporarily unavailable. "
                    f"Verifiers should retry. Detail: {exc}"
                ),
            },
            headers={"Cache-Control": "no-store", "Access-Control-Allow-Origin": "*"},
        )
    return JSONResponse(
        content=body,
        headers={
            "Cache-Control": "public, max-age=60, s-maxage=300",
            "Access-Control-Allow-Origin": "*",
        },
    )


@app.get("/api/health/ready")
async def health_ready(db: AsyncSession = Depends(get_db)):
    """Kubernetes-style readiness: verifies database connectivity.

    With ``DEFAULT_STORAGE_BACKEND=filesystem`` it also probes the store.
    """
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="database_unavailable") from None
    if (settings.default_storage_backend or "").strip() != "filesystem":
        return {"status": "ready", "database": "ok"}
    # The filesystem store has no service of its own to probe, so readiness
    # checks it here: present, initialised, and accepting a write/read/delete.
    from app.core.storage.registry import get_storage_backend

    try:
        get_storage_backend("filesystem").health_check()
    except StorageError as exc:
        log.error("Readiness: filesystem storage unavailable: %s", exc)
        raise HTTPException(status_code=503, detail="storage_unavailable") from None
    return {"status": "ready", "database": "ok", "storage": "ok"}


@app.get("/api/v1/edition")
async def edition():
    """Public: returns current edition (community | enterprise). UI uses this to show/hide commercial features."""
    fe = (settings.frontend_base_url or "").strip()
    payload = {
        "edition": settings.edition,
        "version": settings.app_version,
        "tenant_isolation_mode": settings.tenant_isolation_mode if tenant_isolation_enabled() else "off",
        # Operator hints for password-reset mail (no per-request user enumeration):
        "smtp_configured": smtp_is_configured(),
        "frontend_base_url": fe,
        "login_branding": {
            "product_name": settings.login_product_name,
            "tagline": settings.login_tagline,
            "sso_button_label": settings.sso_button_label,
        },
        "demo_credentials": demo_credentials_for_public_edition(settings),
    }
    if settings.edition == "enterprise":
        st = commercial_license_status()
        payload["license_enforcement"] = settings.license_enforcement
        payload["license_valid"] = bool(st.get("valid"))
        payload["scim_service_root"] = (
            f"{(settings.api_public_url or '').rstrip('/')}{settings.api_v1_prefix}/scim/v2"
        )
    return payload


@app.get("/api/v1/dashboard/stats")
async def dashboard_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate catalogue counts for the dashboard."""
    try:
        m = await db.execute(
            select(func.count())
            .select_from(ModelAsset)
            .where(
                catalog_access_predicate(
                    ModelAsset.organization_id,
                    ModelAsset.project_id,
                    ModelAsset.id,
                    ModelAsset.approval_status,
                    "model",
                    user,
                archived_at_column=ModelAsset.archived_at,
            )
            )
        )
        p = await db.execute(
            select(func.count())
            .select_from(PromptAsset)
            .where(
                catalog_access_predicate(
                    PromptAsset.organization_id,
                    PromptAsset.project_id,
                    PromptAsset.id,
                    PromptAsset.approval_status,
                    "prompt",
                    user,
                archived_at_column=PromptAsset.archived_at,
            )
            )
        )
        d = await db.execute(
            select(func.count())
            .select_from(DatasetAsset)
            .where(
                catalog_access_predicate(
                    DatasetAsset.organization_id,
                    DatasetAsset.project_id,
                    DatasetAsset.id,
                    DatasetAsset.approval_status,
                    "dataset",
                    user,
                archived_at_column=DatasetAsset.archived_at,
            )
            )
        )
        a = await db.execute(
            select(func.count())
            .select_from(ApplicationAsset)
            .where(
                catalog_access_predicate(
                    ApplicationAsset.organization_id,
                    ApplicationAsset.project_id,
                    ApplicationAsset.id,
                    ApplicationAsset.approval_status,
                    "application",
                    user,
                archived_at_column=ApplicationAsset.archived_at,
            )
            )
        )
        t = await db.execute(
            select(func.count())
            .select_from(ToolAsset)
            .where(
                catalog_access_predicate(
                    ToolAsset.organization_id,
                    ToolAsset.project_id,
                    ToolAsset.id,
                    ToolAsset.approval_status,
                    "tool",
                    user,
                archived_at_column=ToolAsset.archived_at,
            )
            )
        )
        ar = await db.execute(
            select(func.count())
            .select_from(ArtifactAsset)
            .where(
                catalog_access_predicate(
                    ArtifactAsset.organization_id,
                    ArtifactAsset.project_id,
                    ArtifactAsset.id,
                    ArtifactAsset.approval_status,
                    "artifact",
                    user,
                archived_at_column=ArtifactAsset.archived_at,
            )
            )
        )
        mo = await db.execute(
            select(func.count())
            .select_from(ModuleAsset)
            .where(catalog_asset_scope(ModuleAsset.organization_id, ModuleAsset.project_id, user))
        )
        return {
            "models": m.scalar() or 0,
            "prompts": p.scalar() or 0,
            "datasets": d.scalar() or 0,
            "applications": a.scalar() or 0,
            "tools": t.scalar() or 0,
            "artifacts": ar.scalar() or 0,
            "modules": mo.scalar() or 0,
        }
    except Exception:
        return {"models": 0, "prompts": 0, "datasets": 0, "applications": 0, "tools": 0, "artifacts": 0, "modules": 0}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=settings.debug)
