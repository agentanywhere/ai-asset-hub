"""Add sovereignty fields to model_assets: jurisdiction, residency region, sovereignty class.

Revision ID: 022_model_sovereignty
Revises: 021_merge_idp_scim_ldap_heads
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "022_model_sovereignty"
down_revision: Union[str, None] = "021_merge_idp_scim_ldap_heads"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("model_assets", sa.Column("jurisdiction", sa.String(length=2), nullable=True))
    op.add_column("model_assets", sa.Column("data_residency_region", sa.String(length=128), nullable=True))
    op.add_column("model_assets", sa.Column("sovereignty_class", sa.String(length=48), nullable=True))
    op.create_index("ix_model_assets_jurisdiction", "model_assets", ["jurisdiction"])
    op.create_index("ix_model_assets_sovereignty_class", "model_assets", ["sovereignty_class"])


def downgrade() -> None:
    op.drop_index("ix_model_assets_sovereignty_class", table_name="model_assets")
    op.drop_index("ix_model_assets_jurisdiction", table_name="model_assets")
    op.drop_column("model_assets", "sovereignty_class")
    op.drop_column("model_assets", "data_residency_region")
    op.drop_column("model_assets", "jurisdiction")
