"""Add is_public (global/platform visibility) to model_assets — the shared
sovereign catalog visible to every tenant under organization isolation.

Revision ID: 023_model_is_public
Revises: 022_model_sovereignty
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "023_model_is_public"
down_revision: Union[str, None] = "022_model_sovereignty"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "model_assets",
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.alter_column("model_assets", "is_public", server_default=None)
    op.create_index("ix_model_assets_is_public", "model_assets", ["is_public"])


def downgrade() -> None:
    op.drop_index("ix_model_assets_is_public", table_name="model_assets")
    op.drop_column("model_assets", "is_public")
