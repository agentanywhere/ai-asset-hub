"""The request's work must be committed before its response is sent.

FastAPI unwinds a ``yield`` dependency's teardown only after the response has been
sent, so committing in ``get_db``'s teardown told the client a write had succeeded
before it was durable. That produced a family of harness failures where an asset was
created, acknowledged with a 201, and then invisible to its own creator on the very
next request. ``CommitBeforeResponseRoute`` moves the commit into the route handler.

These tests pin the three properties that fix has to hold:

1. the commit happens before the response starts going out,
2. a commit that fails becomes a 500 rather than a lost 201,
3. every API route is covered, so no future router can quietly opt out.

Properties 1 and 2 are asserted on a minimal app that mounts the real route class and
the real ``get_db`` against the real database, but no middleware. That is deliberate.
Three of the production app's four middlewares (``ProductSignalsMiddleware``,
``AuthenticatedPrincipalRateLimitMiddleware``, ``MetricsAuthenticationMiddleware``) are
``BaseHTTPMiddleware``, which buffers the inner response and forwards it from a separate
task, so an observer wrapped around the whole app records the forwarded send rather than
the router's own and cannot see the true ordering. Dropping the middleware moves the
observation point to where the router actually sends, which is the boundary under test.
The extra concurrency middleware adds can only widen the window, not close it.

Run via ``./scripts/run_combined_coverage.sh``, which provisions Postgres and MinIO with
matching credentials. The last two tests exercise the real app and need both.
"""
from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi import APIRouter, Depends, FastAPI
from httpx import ASGITransport
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.unit_of_work import CommitBeforeResponseRoute


pytestmark = pytest.mark.integration


def _minimal_app(order: list[str], fail_commit: bool = False) -> FastAPI:
    """A router carrying the real route class and the real session dependency.

    The endpoint issues a real statement so the session has work to commit; without
    that, a commit is a no-op and the ordering assertion would prove nothing.
    """
    router = APIRouter(route_class=CommitBeforeResponseRoute)

    @router.post("/write")
    async def write(db: AsyncSession = Depends(get_db)):
        await db.execute(text("SELECT 1"))
        order.append("endpoint")
        return {"ok": True}

    app = FastAPI()
    app.include_router(router)

    original_commit = AsyncSession.commit

    async def observed_commit(self, *args, **kwargs):
        order.append("commit")
        if fail_commit:
            raise RuntimeError("commit refused by the database")
        return await original_commit(self, *args, **kwargs)

    app.state._patched = (original_commit, observed_commit)
    return app


async def _post_write(app: FastAPI, order: list[str]) -> httpx.Response:
    original_commit, observed_commit = app.state._patched

    async def recording_app(scope, receive, send):
        async def recording_send(message):
            if message["type"] == "http.response.start":
                order.append(f"sent:{message['status']}")
            await send(message)

        await app(scope, receive, recording_send)

    AsyncSession.commit = observed_commit
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=recording_app),
            base_url="http://test",
        ) as ac:
            return await ac.post("/write")
    finally:
        AsyncSession.commit = original_commit


async def test_commit_precedes_response_send(client):
    """Ordering must be endpoint, then commit, then the response going out.

    Takes ``client`` only for its schema setup; the assertion runs against the minimal
    app built below, not against the fixture's app.
    """
    order: list[str] = []
    app = _minimal_app(order)

    r = await _post_write(app, order)
    assert r.status_code == 200, r.text

    assert "commit" in order, f"nothing was committed: {order}"
    sent = [i for i, e in enumerate(order) if e.startswith("sent:")]
    assert sent, f"response start never observed: {order}"
    assert order.index("commit") < sent[0], (
        f"the commit must precede the response being sent, got {order}"
    )


async def test_failed_commit_becomes_an_error_not_a_success(client):
    """A refused commit must not be reported to the caller as success.

    Before the fix the commit ran after the response, so a failure here could not be
    reported at all: the client kept its 201 and the row was gone.
    """
    order: list[str] = []
    app = _minimal_app(order, fail_commit=True)

    with pytest.raises(RuntimeError, match="commit refused"):
        # Starlette re-raises rather than serving the 500 a real deployment returns.
        # What matters is that no 2xx reached the caller, asserted below.
        await _post_write(app, order)

    assert not any(e.startswith("sent:2") for e in order), (
        f"a refused commit was still acknowledged as success: {order}"
    )


async def _login(client) -> dict[str, str]:
    from app.core.config import settings
    r = await client.post(
        "/api/v1/auth/login",
        data={"username": settings.admin_email, "password": settings.admin_password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_write_is_readable_immediately_after_its_own_response(client):
    """Smoke check on the real app: a create is readable with no retry or sleep.

    In-process this cannot reproduce the race, because the caller and the server share
    one event loop and one session. It is here to catch a gross regression in the
    read-your-write path, not as the evidence for the fix.
    """
    headers = await _login(client)
    r = await client.post(
        "/api/v1/models",
        headers=headers,
        json={"name": f"uow-raw-{uuid.uuid4().hex[:8]}", "description": "uow"},
    )
    assert r.status_code == 201, r.text
    asset_id = r.json()["id"]

    got = await client.get(f"/api/v1/models/{asset_id}", headers=headers)
    assert got.status_code == 200, (
        f"a just-acknowledged create was not readable: {got.status_code} {got.text}"
    )


async def test_audit_event_shares_the_request_transaction(client):
    """An audited action cannot be acknowledged and then rolled back.

    ``record_audit_event`` only flushes on the session it is given, so the audit row
    and the business change commit together. If the audit write ever moved to its own
    session, or committed independently, the two could diverge; assert the audit row
    is durable as soon as the create it describes has answered.
    """
    headers = await _login(client)
    name = f"uow-audit-{uuid.uuid4().hex[:8]}"
    r = await client.post(
        "/api/v1/models", headers=headers, json={"name": name, "description": "uow"}
    )
    assert r.status_code == 201, r.text
    asset_id = r.json()["id"]

    events = await client.get(
        "/api/v1/audit/events",
        headers=headers,
        params={"resource_type": "model", "resource_id": asset_id, "limit": 20},
    )
    assert events.status_code == 200, events.text
    body = events.json()
    rows = body["items"] if isinstance(body, dict) and "items" in body else body
    assert any(e.get("action") == "model.create" for e in rows), (
        f"audit row not committed with the create it describes: {rows}"
    )


def test_every_api_route_commits_before_responding():
    """No router may opt out, by omission or otherwise.

    The fix is central precisely so a new router cannot forget it. FastAPI 0.140
    resolves included routers lazily through ``_IncludedRouter``, so walk that
    indirection rather than trusting ``app.routes`` to be flat.
    """
    from fastapi.routing import APIRoute

    from app.main import app

    def walk(router, prefix=""):
        for route in router.routes:
            if isinstance(route, APIRoute):
                yield prefix + route.path, type(route)
                continue
            included = getattr(route, "original_router", None)
            context = getattr(route, "include_context", None)
            if isinstance(included, APIRouter):
                yield from walk(included, prefix + (getattr(context, "prefix", "") or ""))

    found = list(walk(app.router))
    assert found, "route walk found nothing; the traversal itself is broken"
    missed = [path for path, cls in found if cls is not CommitBeforeResponseRoute]
    assert not missed, (
        f"{len(missed)} route(s) still commit after responding: {missed[:10]}"
    )
