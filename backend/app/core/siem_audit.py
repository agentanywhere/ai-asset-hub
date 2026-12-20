"""Optional SIEM fan-out hook for the Community audit recorder."""
from __future__ import annotations

from app.core.commercial_plugin import get_commercial_module


def emit_audit_syslog_async(**event) -> None:
    module = get_commercial_module("core.siem_audit")
    if module:
        module.emit_audit_syslog_async(**event)
