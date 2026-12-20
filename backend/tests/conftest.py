"""Pytest fixtures. Integration tests require DATABASE_URL (e.g. Postgres)."""
import asyncio
import hashlib
import os
import pytest
import httpx
from httpx import ASGITransport


# Ensure TESTING=1 so lifespan skips MinIO ensure_bucket
os.environ.setdefault("TESTING", "1")


MINIO_SETUP_HINT = (
    "MinIO is not reachable with the configured credentials "
    "(MINIO_ENDPOINT=%s, MINIO_ACCESS_KEY=%s): %s. "
    "Integration tests need both Postgres and MinIO with matching credentials. "
    "Run them via ./scripts/run_combined_coverage.sh (it provisions both and exports "
    "the credentials); running `pytest tests/integration` bare falls back to the "
    "minioadmin defaults and fails on object-storage tests."
)


@pytest.fixture(scope="session", autouse=True)
def _require_minio_for_integration(request):
    """Fail fast when integration tests run without usable MinIO credentials.

    A skip here is how a suite quietly stops testing object storage, so this is a
    hard failure naming the supported invocation.
    """
    if not os.environ.get("DATABASE_URL"):
        return
    session = request.session
    wants_integration = any(
        "integration" in str(getattr(item, "fspath", "")) for item in session.items
    )
    if not wants_integration:
        return

    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    try:
        from minio import Minio

        client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        client.bucket_exists(settings.minio_bucket)
    except Exception as e:
        pytest.exit(
            MINIO_SETUP_HINT
            % (settings.minio_endpoint, settings.minio_access_key, e),
            returncode=1,
        )


@pytest.fixture(autouse=True)
def _noop_module_object_storage_for_integration(monkeypatch, request):
    """Keep legacy module upload tests independent of object storage."""
    if os.environ.get("TESTING") != "1":
        return
    if not request.node.get_closest_marker("integration"):
        return
    if not os.environ.get("DATABASE_URL"):
        return
    # Preserve the production delegation to content_service, replacing only its
    # storage sink while the legacy route invokes it.
    import app.main  # noqa: F401 — register routes
    from app.api import modules_api
    from app.core import content_service

    original_attach = modules_api.attach_uploaded

    def _hash_stream(_key, stream, **_kwargs):
        content = stream.read()
        return len(content), hashlib.sha256(content).hexdigest()

    class _NoopBackend:
        put_object_streaming = staticmethod(_hash_stream)

        @staticmethod
        def remove_object(_key):
            return None

    async def _attach_without_storage(*args, **kwargs):
        with monkeypatch.context() as storage_patch:
            storage_patch.setattr(
                content_service, "_backend_for_version", lambda _version: _NoopBackend()
            )
            return await original_attach(*args, **kwargs)

    monkeypatch.setattr(modules_api, "attach_uploaded", _attach_without_storage)


@pytest.fixture(autouse=True)
def _isolate_rate_limiter_for_tests(monkeypatch, request):
    """Keep login rate limits from poisoning sibling integration tests via Redis."""
    if not request.node.get_closest_marker("integration") and "unit" not in str(
        getattr(request.node, "fspath", "")
    ):
        # Still reset for unit rate-limit tests imported under tests/unit
        pass
    from app.core.rate_limit import reset_memory_store_for_tests

    reset_memory_store_for_tests()

    async def _no_redis():
        return None

    monkeypatch.setattr("app.core.rate_limit._get_redis", _no_redis)
    yield
    reset_memory_store_for_tests()


@pytest.fixture(autouse=True)
async def _dispose_async_engine_between_integration_tests(request):
    """pytest-asyncio uses a fresh loop per test; recycle the shared asyncpg pool."""
    if not request.node.get_closest_marker("integration"):
        yield
        return
    from app.core.token_revocation import reset_revocation_client_for_tests

    await reset_revocation_client_for_tests()
    yield
    from app.core.database import engine

    await reset_revocation_client_for_tests()
    await engine.dispose()


async def _async_client():
    """Async HTTP client with app lifespan. Requires DATABASE_URL (Postgres)."""
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required for integration tests (e.g. Postgres)")
    from app.core.config import get_settings
    get_settings.cache_clear()
    from app.main import app
    from asgi_lifespan import LifespanManager
    async with LifespanManager(app):
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as ac:
            yield ac


@pytest.fixture
def client(event_loop):
    """Provide async HTTP client to tests; drive async fixture in event loop."""
    gen = _async_client()
    try:
        client_val = event_loop.run_until_complete(gen.__anext__())
        yield client_val
    finally:
        try:
            event_loop.run_until_complete(gen.__anext__())
        except StopAsyncIteration:
            pass
