"""Add metadata fields required by the uniform version PATCH contract.

Revision ID: 032_version_patch_metadata
Revises:     031_orm_name_index_alignment
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "032_version_patch_metadata"
down_revision: Union[str, None] = "031_orm_name_index_alignment"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("model_versions", "dataset_versions", "prompt_versions"):
        op.add_column(table, sa.Column("changelog", sa.Text(), nullable=True))
    op.add_column(
        "module_versions",
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("module_versions", "metadata")
    for table in ("prompt_versions", "dataset_versions", "model_versions"):
        op.drop_column(table, "changelog")
