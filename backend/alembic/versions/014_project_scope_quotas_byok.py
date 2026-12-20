"""Project-scoped tenancy, org quotas, BYOK reference, user↔project membership.

Revision ID: 014_project_quotas
Revises: 013_saml_nameid
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "014_project_quotas"
down_revision: Union[str, None] = "013_saml_nameid"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("max_catalog_assets", sa.Integer(), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("max_artifact_storage_bytes", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("kms_key_reference", sa.String(length=512), nullable=True),
    )

    op.create_table(
        "user_project_memberships",
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_user_project_memberships_project_id", "user_project_memberships", ["project_id"])

    for table in (
        "model_assets",
        "dataset_assets",
        "prompt_assets",
        "artifact_assets",
        "application_assets",
        "tool_assets",
        "module_assets",
    ):
        op.add_column(
            table,
            sa.Column(
                "project_id",
                sa.String(length=36),
                sa.ForeignKey("projects.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.create_index(f"ix_{table}_project_id", table, ["project_id"])


def downgrade() -> None:
    for table in (
        "module_assets",
        "tool_assets",
        "application_assets",
        "artifact_assets",
        "prompt_assets",
        "dataset_assets",
        "model_assets",
    ):
        op.drop_index(f"ix_{table}_project_id", table_name=table)
        op.drop_column(table, "project_id")

    op.drop_index("ix_user_project_memberships_project_id", table_name="user_project_memberships")
    op.drop_table("user_project_memberships")

    op.drop_column("organizations", "kms_key_reference")
    op.drop_column("organizations", "max_artifact_storage_bytes")
    op.drop_column("organizations", "max_catalog_assets")
