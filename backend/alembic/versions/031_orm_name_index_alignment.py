"""Ensure partial unique indexes exist on model/dataset/prompt assets; drop any
remaining global unique constraints on the name column.

Migration 009 already created these indexes and dropped the global constraints on
databases that ran that migration cleanly.  This migration is a safe, idempotent
catch-up for environments where the constraints may still exist or the indexes
are missing.

Downgrade is intentionally a no-op: recreating a global unique on name would
break existing multi-tenant data.

Revision ID: 031_orm_name_index_alignment
Revises:     030_model_location_sweep
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "031_orm_name_index_alignment"
down_revision: Union[str, None] = "030_model_location_sweep"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop leftover global unique constraints (safe if already gone).
    for table, constraint in (
        ("model_assets",   "model_assets_name_key"),
        ("dataset_assets", "dataset_assets_name_key"),
        ("prompt_assets",  "prompt_assets_name_key"),
    ):
        op.execute(sa.text(f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{constraint}"'))

    # Per-tenant partial unique indexes (009 pattern, idempotent via IF NOT EXISTS).
    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_model_assets_org_name"
        " ON model_assets (organization_id, name)"
        " WHERE organization_id IS NOT NULL"
    ))
    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_model_assets_name_legacy"
        " ON model_assets (name)"
        " WHERE organization_id IS NULL"
    ))

    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_assets_org_name"
        " ON dataset_assets (organization_id, name)"
        " WHERE organization_id IS NOT NULL"
    ))
    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_assets_name_legacy"
        " ON dataset_assets (name)"
        " WHERE organization_id IS NULL"
    ))

    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_prompt_assets_org_name"
        " ON prompt_assets (organization_id, name)"
        " WHERE organization_id IS NOT NULL"
    ))
    op.execute(sa.text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_prompt_assets_name_legacy"
        " ON prompt_assets (name)"
        " WHERE organization_id IS NULL"
    ))


def downgrade() -> None:
    # Intentional no-op — recreating a global unique constraint on name would
    # violate existing multi-tenant rows where the same name appears under
    # different organizations.
    pass
