"""SCIM 2.0: org bearer token hash; user externalId for IdP correlation.

Revision ID: 018_scim_provisioning
Revises: 017_benchmark_presets_usage_org
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "018_scim_provisioning"
down_revision: Union[str, None] = "017_benchmark_presets_usage_org"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("scim_bearer_token_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_organizations_scim_bearer_token_hash",
        "organizations",
        ["scim_bearer_token_hash"],
        unique=False,
    )

    op.add_column(
        "users",
        sa.Column("scim_external_id", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_users_scim_external_id", "users", ["scim_external_id"], unique=False)

    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_users_org_scim_external
        ON users (organization_id, scim_external_id)
        WHERE scim_external_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_users_org_scim_external")
    op.drop_index("ix_users_scim_external_id", table_name="users")
    op.drop_column("users", "scim_external_id")

    op.drop_index("ix_organizations_scim_bearer_token_hash", table_name="organizations")
    op.drop_column("organizations", "scim_bearer_token_hash")
