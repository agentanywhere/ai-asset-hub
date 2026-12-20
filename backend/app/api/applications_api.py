"""Applications API: thin factory wrapper.

DELETE /{id} is now archive (204), not hard delete. This is a breaking change
used throughout the catalogue. Hard delete is available through DELETE /{id}/purge to administrators only.
"""
from app.api._asset_router import build_asset_router
from app.api.asset_configs import APPLICATION_CONFIG

router = build_asset_router(APPLICATION_CONFIG)
