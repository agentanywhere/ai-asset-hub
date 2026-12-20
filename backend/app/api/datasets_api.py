"""Datasets API: thin factory wrapper."""
from app.api._asset_router import build_asset_router
from app.api.asset_configs import DATASET_CONFIG

router = build_asset_router(DATASET_CONFIG)
