"""Per-organization OIDC/SAML IdP overrides (Enterprise).

Revision ID: 020_organization_idp
Revises: 019_named_harnesses_gate
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "020_organization_idp"
down_revision: Union[str, None] = "019_named_harnesses_gate"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organization_idp",
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("oidc_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("oidc_issuer", sa.Text(), nullable=True),
        sa.Column("oidc_client_id", sa.Text(), nullable=True),
        sa.Column("oidc_client_secret", sa.Text(), nullable=True),
        sa.Column("saml_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("saml_idp_metadata_url", sa.Text(), nullable=True),
        sa.Column("saml_idp_metadata_path", sa.Text(), nullable=True),
        sa.Column("saml_idp_entity_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            server_onupdate=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("organization_id"),
    )


def downgrade() -> None:
    op.drop_table("organization_idp")
