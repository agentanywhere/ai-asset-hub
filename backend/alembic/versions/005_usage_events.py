"""Add usage_events table for analytics and ranking.

Revision ID: 005_usage_events
Revises: 004_embeddings
Create Date: 2026-04-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "005_usage_events"
down_revision: Union[str, None] = "004_embeddings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "usage_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("asset_type", sa.String(32), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_usage_events_event_type", "usage_events", ["event_type"])
    op.create_index("ix_usage_events_asset_type", "usage_events", ["asset_type"])
    op.create_index("ix_usage_events_asset_id", "usage_events", ["asset_id"])
    op.create_index("ix_usage_events_user_id", "usage_events", ["user_id"])
    op.create_index("ix_usage_events_created_at", "usage_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_usage_events_created_at", "usage_events")
    op.drop_index("ix_usage_events_user_id", "usage_events")
    op.drop_index("ix_usage_events_asset_id", "usage_events")
    op.drop_index("ix_usage_events_asset_type", "usage_events")
    op.drop_index("ix_usage_events_event_type", "usage_events")
    op.drop_table("usage_events")

