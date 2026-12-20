"""Add archive columns to all asset tables.

Adds archived_at, archived_by_user_id (FK → users SET NULL), and archive_reason
to the seven first-class asset tables so that soft-archive is possible without
hard-deleting records.

Revision ID: 027_archive_columns
Revises:     026_content_block_lifecycle
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "027_archive_columns"
down_revision: Union[str, None] = "026_content_block_lifecycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ASSET_TABLES = (
    "model_assets",
    "dataset_assets",
    "prompt_assets",
    "application_assets",
    "tool_assets",
    "artifact_assets",
    "module_assets",
)


def upgrade() -> None:
    for tbl in _ASSET_TABLES:
        op.add_column(tbl, sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        op.add_column(
            tbl,
            sa.Column(
                "archived_by_user_id",
                sa.String(36),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.add_column(tbl, sa.Column("archive_reason", sa.Text(), nullable=True))
        op.create_index(f"ix_{tbl}_archived_at", tbl, ["archived_at"])


def downgrade() -> None:
    for tbl in reversed(_ASSET_TABLES):
        op.drop_index(f"ix_{tbl}_archived_at", table_name=tbl)
        op.drop_column(tbl, "archive_reason")
        op.drop_column(tbl, "archived_by_user_id")
        op.drop_column(tbl, "archived_at")
