"""Tools API: thin factory wrapper.

DELETE /{id} is now archive (204), not hard delete. Hard delete via DELETE /{id}/purge.
"""
from app.api._asset_router import build_asset_router
from app.api.asset_configs import TOOL_CONFIG

router = build_asset_router(TOOL_CONFIG)
