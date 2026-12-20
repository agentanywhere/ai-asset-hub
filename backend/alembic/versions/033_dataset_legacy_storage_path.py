"""Retain deprecated dataset storage paths outside the active content block.

Revision ID: 033_dataset_legacy_storage_path
Revises:     032_version_patch_metadata
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "033_dataset_legacy_storage_path"
down_revision: Union[str, None] = "032_version_patch_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "dataset_versions",
        sa.Column("legacy_storage_path", sa.String(length=512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("dataset_versions", "legacy_storage_path")
