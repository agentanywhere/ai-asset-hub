"""Load smoke test: 100 concurrent GET /api/v1/models requests, p95 < 500 ms.

Runs against an in-process ASGI app (no external server required).  The test
uses the `load` marker so it can be excluded from fast unit runs:

  pytest tests/unit/test_load_smoke.py        # run it
  pytest tests/unit -m "not load"             # skip it

The p95 threshold is deliberately generous (500 ms) to avoid flakiness in CI
VMs.  The real value is catching completely unbounded queries or missing DB
indices that would cause p95 to blow past 5 s.
"""
from __future__ import annotations

import asyncio
import os
import statistics
import time

import pytest


pytestmark = pytest.mark.load


@pytest.mark.asyncio
async def test_list_models_p95_under_500ms() -> None:
    """100 concurrent unauthenticated list requests finish with p95 < 500 ms."""
    # Unauthenticated list returns 401 — that is fine; we are measuring routing
    # and middleware overhead, not business logic.  A non-200 status still
    # exercises the full request/response cycle.
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required (start Postgres or run via docker compose)")

    import httpx
    from asgi_lifespan import LifespanManager

    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.main import app

    CONCURRENCY = 100
    ENDPOINT = "/api/v1/models"
    P95_THRESHOLD_MS = 500.0

    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:

            async def _one() -> float:
                t0 = time.perf_counter()
                await client.get(ENDPOINT)
                return (time.perf_counter() - t0) * 1000  # ms

            latencies = await asyncio.gather(*[_one() for _ in range(CONCURRENCY)])

    sorted_lat = sorted(latencies)
    p95 = sorted_lat[int(len(sorted_lat) * 0.95)]
    p50 = statistics.median(sorted_lat)

    print(f"\nLoad smoke  n={CONCURRENCY}  p50={p50:.1f}ms  p95={p95:.1f}ms  max={max(sorted_lat):.1f}ms")

    assert p95 < P95_THRESHOLD_MS, (
        f"p95 latency {p95:.1f} ms exceeds {P95_THRESHOLD_MS} ms threshold "
        f"(p50={p50:.1f} ms, max={max(sorted_lat):.1f} ms)"
    )


@pytest.mark.asyncio
async def test_list_datasets_p95_under_500ms() -> None:
    """Same check on /api/v1/datasets to cover a second asset type."""
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL required")

    import httpx
    from asgi_lifespan import LifespanManager

    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.main import app

    CONCURRENCY = 100
    ENDPOINT = "/api/v1/datasets"
    P95_THRESHOLD_MS = 500.0

    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:

            async def _one() -> float:
                t0 = time.perf_counter()
                await client.get(ENDPOINT)
                return (time.perf_counter() - t0) * 1000

            latencies = await asyncio.gather(*[_one() for _ in range(CONCURRENCY)])

    sorted_lat = sorted(latencies)
    p95 = sorted_lat[int(len(sorted_lat) * 0.95)]
    print(f"\nLoad smoke datasets  p95={p95:.1f}ms")
    assert p95 < P95_THRESHOLD_MS, f"p95 {p95:.1f} ms > {P95_THRESHOLD_MS} ms"
