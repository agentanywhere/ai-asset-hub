"""Add asset_embeddings table for semantic search (C2).

Revision ID: 004_embeddings
Revises: 003_saved_searches
Create Date: 2025-03-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "004_embeddings"
down_revision: Union[str, None] = "003_saved_searches"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "asset_embeddings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("asset_type", sa.String(32), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=False),
        sa.Column("embedding", sa.dialects.postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_asset_embeddings_asset_type", "asset_embeddings", ["asset_type"])
    op.create_index("ix_asset_embeddings_asset_id", "asset_embeddings", ["asset_id"])
    op.create_unique_constraint("uq_asset_embedding", "asset_embeddings", ["asset_type", "asset_id"])


def downgrade() -> None:
    op.drop_constraint("uq_asset_embedding", "asset_embeddings", type_="unique")
    op.drop_index("ix_asset_embeddings_asset_id", "asset_embeddings")
    op.drop_index("ix_asset_embeddings_asset_type", "asset_embeddings")
    op.drop_table("asset_embeddings")
