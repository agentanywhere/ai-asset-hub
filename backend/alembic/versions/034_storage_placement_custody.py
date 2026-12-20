"""Add per-version storage placement columns and organisation custody mode.

Nullable storage_backend / storage_bucket / storage_region on all seven version
tables mean "use the deployment default". organizations.default_custody_mode
defaults to 'tiered' (custody | reference | tiered).

Revision ID: 034_storage_placement_custody
Revises:     033_dataset_legacy_storage_path
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "034_storage_placement_custody"
down_revision: Union[str, None] = "033_dataset_legacy_storage_path"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_VERSION_TABLES = (
    "model_versions",
    "dataset_versions",
    "prompt_versions",
    "module_versions",
    "artifact_versions",
    "application_versions",
    "tool_versions",
)


def upgrade() -> None:
    for table in _VERSION_TABLES:
        op.add_column(
            table,
            sa.Column("storage_backend", sa.String(length=32), nullable=True),
        )
        op.add_column(
            table,
            sa.Column("storage_bucket", sa.String(length=255), nullable=True),
        )
        op.add_column(
            table,
            sa.Column("storage_region", sa.String(length=64), nullable=True),
        )

    op.add_column(
        "organizations",
        sa.Column(
            "default_custody_mode",
            sa.String(length=16),
            nullable=False,
            server_default="tiered",
        ),
    )


def downgrade() -> None:
    op.drop_column("organizations", "default_custody_mode")
    for table in reversed(_VERSION_TABLES):
        op.drop_column(table, "storage_region")
        op.drop_column(table, "storage_bucket")
        op.drop_column(table, "storage_backend")
