"""Discovery and lifecycle seam for the optional Commercial package."""
from __future__ import annotations

import importlib
import logging
from types import ModuleType
from typing import Any

from fastapi import FastAPI

from app.core.config import settings

log = logging.getLogger(__name__)

PLUGIN_PACKAGE = "aihub_commercial"
_active_plugin: ModuleType | None = None
_last_status: dict[str, Any] = {
    "enforcement": False,
    "valid": False,
    "reason": "plugin_not_loaded",
}


def activate_commercial_plugin(application: FastAPI, *, prefix: str) -> bool:
    """Register the plugin only for a Commercial deployment with a valid licence."""
    global _active_plugin, _last_status

    _active_plugin = None
    if settings.edition != "enterprise":
        _last_status = {
            "enforcement": settings.license_enforcement,
            "valid": False,
            "reason": "community_edition",
        }
        return False

    try:
        plugin = importlib.import_module(PLUGIN_PACKAGE)
    except ModuleNotFoundError as exc:
        if exc.name != PLUGIN_PACKAGE:
            raise
        _last_status = {
            "enforcement": settings.license_enforcement,
            "valid": False,
            "reason": "plugin_missing",
        }
        log.info("Commercial plugin is not installed; paid routes are disabled")
        return False

    status = plugin.license_status()
    _last_status = dict(status)
    if not status.get("valid"):
        log.warning("Commercial plugin licence is not valid; paid routes are disabled")
        return False

    _active_plugin = plugin
    plugin.register(application, prefix=prefix)
    return True


def commercial_plugin_active() -> bool:
    return _active_plugin is not None


def commercial_license_status() -> dict[str, Any]:
    return dict(_last_status)


def require_active_commercial_plugin() -> None:
    plugin = _active_plugin
    if plugin is None:
        try:
            plugin = importlib.import_module(PLUGIN_PACKAGE)
        except ModuleNotFoundError as exc:
            if exc.name != PLUGIN_PACKAGE:
                raise
            plugin = None
    if plugin is None:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires the installed and licensed Commercial Edition plugin.",
        )
    plugin.require_valid_license_if_enforced()


def get_commercial_module(relative_name: str) -> ModuleType | None:
    if _active_plugin is None:
        return None
    return importlib.import_module(f"{_active_plugin.__name__}.{relative_name}")


async def start_commercial_services() -> None:
    if _active_plugin is not None:
        await _active_plugin.start_services()


async def stop_commercial_services() -> None:
    if _active_plugin is not None:
        await _active_plugin.stop_services()
