"""Optional product webhooks (approvals, quota pressure, 403 bursts) — separate from ops Alertmanager."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

import httpx
from starlette.requests import Request

from app.core.config import settings
from app.core.url_guard import UrlGuardError, validate_outbound_url

log = logging.getLogger(__name__)

_notification_slot_last: dict[str, float] = {}
_forbidden_buckets: dict[str, deque[float]] = defaultdict(deque)
_forbidden_spike_sent_at: dict[str, float] = {}


def consume_notification_slot(key: str, cooldown_seconds: float) -> bool:
    """Return True if enough time passed since last notify for this key (single-flight throttle)."""
    now = time.monotonic()
    prev = _notification_slot_last.get(key)
    if prev is None or now - prev >= cooldown_seconds:
        _notification_slot_last[key] = now
        return True
    return False


async def notify_product_event(event: str, payload: dict) -> None:
    """POST JSON to PRODUCT_NOTIFICATIONS_WEBHOOK_URL when set; HMAC like module/eval webhooks."""
    url = settings.product_notifications_webhook_url
    if not url:
        return
    body = {
        "event": event,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        **payload,
    }
    raw = json.dumps(body, separators=(",", ":"), default=str).encode("utf-8")
    headers: dict[str, str] = {"Content-Type": "application/json", "X-AIHub-Event": event}
    secret = settings.product_notifications_webhook_secret
    if secret:
        sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        headers["X-Hub-Signature-256"] = f"sha256={sig}"
    try:
        validated_url = validate_outbound_url(url)
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(validated_url, content=raw, headers=headers)
            if r.status_code >= 400:
                log.warning("Product webhook returned %s: %s", r.status_code, r.text[:500])
    except UrlGuardError as e:
        log.warning("Product webhook skipped because URL is not allowed: %s", e)
    except Exception as e:  # noqa: BLE001
        log.warning("Product webhook failed: %s", e, exc_info=settings.debug)


def schedule_product_event(event: str, payload: dict) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(notify_product_event(event, payload))


def record_forbidden_spike(request: Request) -> None:
    if not settings.product_notifications_webhook_url:
        return
    client_host = request.client.host if request.client else "unknown"
    auth = (request.headers.get("authorization") or "")[:24]
    h = hashlib.sha256(f"{client_host}:{auth}".encode()).hexdigest()[:16]
    bucket = f"{client_host}:{h}"
    now = time.time()
    window = float(settings.product_notification_403_window_seconds)
    dq = _forbidden_buckets[bucket]
    dq.append(now)
    while dq and dq[0] < now - window:
        dq.popleft()
    if len(dq) < int(settings.product_notification_403_threshold):
        return
    cool = float(settings.product_notification_403_cooldown_seconds)
    last = _forbidden_spike_sent_at.get(bucket, 0)
    if now - last < cool:
        return
    _forbidden_spike_sent_at[bucket] = now
    schedule_product_event(
        "http.forbidden_spike",
        {
            "bucket": bucket,
            "count_403": len(dq),
            "window_seconds": window,
            "path": request.url.path,
        },
    )
