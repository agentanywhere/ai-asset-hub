"""Models API: factory-generated CRUD/versions/content plus model-specific routes."""
from app.api._asset_router import build_asset_router
from app.api.asset_configs import MODEL_CONFIG

router = build_asset_router(MODEL_CONFIG)
