"""Optional outbound webhooks (e.g. module governance notifications)."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone

import httpx

from app.core.config import settings
from app.core.url_guard import UrlGuardError, validate_outbound_url

log = logging.getLogger(__name__)


async def notify_module_event(event: str, payload: dict) -> None:
    """
    POST JSON to settings.module_webhook_url if set.
    Payload includes event, event_id (ISO time), and your business fields.
    If module_webhook_secret is set, sends X-Hub-Signature-256: sha256=hex.
    """
    if not settings.module_webhook_url:
        return
    body = {
        "event": event,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        **payload,
    }
    raw = json.dumps(body, separators=(",", ":"), default=str).encode("utf-8")
    headers: dict[str, str] = {"Content-Type": "application/json", "X-AIHub-Event": event}
    secret = settings.module_webhook_secret
    if secret:
        sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        headers["X-Hub-Signature-256"] = f"sha256={sig}"
    try:
        url = validate_outbound_url(
            settings.module_webhook_url,
            allow_private=settings.url_guard_allow_private,
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(url, content=raw, headers=headers)
            if r.status_code >= 400:
                log.warning("Module webhook returned %s: %s", r.status_code, r.text[:500])
    except UrlGuardError as e:
        log.warning("Module webhook skipped because URL is not allowed: %s", e)
    except Exception as e:  # noqa: BLE001
        log.warning("Module webhook failed: %s", e, exc_info=settings.debug)


async def notify_evaluation_event(event: str, payload: dict) -> None:
    """
    POST JSON to settings.eval_webhook_url when set (evaluation_run.created / .updated,
    plus promotion_gate-driven evaluation_run.promotion_ready / evaluation_run.threshold_breach).
    Same signing convention as module webhooks.
    """
    if not settings.eval_webhook_url:
        return
    body = {
        "event": event,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        **payload,
    }
    raw = json.dumps(body, separators=(",", ":"), default=str).encode("utf-8")
    headers: dict[str, str] = {"Content-Type": "application/json", "X-AIHub-Event": event}
    secret = settings.eval_webhook_secret
    if secret:
        sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        headers["X-Hub-Signature-256"] = f"sha256={sig}"
    try:
        url = validate_outbound_url(
            settings.eval_webhook_url,
            allow_private=settings.url_guard_allow_private,
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(url, content=raw, headers=headers)
            if r.status_code >= 400:
                log.warning("Eval webhook returned %s: %s", r.status_code, r.text[:500])
    except UrlGuardError as e:
        log.warning("Eval webhook skipped because URL is not allowed: %s", e)
    except Exception as e:  # noqa: BLE001
        log.warning("Eval webhook failed: %s", e, exc_info=settings.debug)
