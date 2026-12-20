"""India/DPDP transparency fields on organizations; optional per-project catalog quotas.

Revision ID: 015_compliance_depth
Revises: 014_project_quotas
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "015_compliance_depth"
down_revision: Union[str, None] = "014_project_quotas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("data_processing_region", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("dpdp_grievance_contact", sa.Text(), nullable=True),
    )
    op.add_column(
        "projects",
        sa.Column("max_catalog_assets", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("projects", "max_catalog_assets")
    op.drop_column("organizations", "dpdp_grievance_contact")
    op.drop_column("organizations", "data_processing_region")
