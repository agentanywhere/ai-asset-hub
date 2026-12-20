"""SCIM Groups + mappings; LDAP directory JSONB; SCIM extension role snapshot.

Revision ID: 020_scim_groups_ldap_directory
Revises: 019_named_harnesses_gate
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "020_scim_groups_ldap_directory"
down_revision: Union[str, None] = "019_named_harnesses_gate"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("ldap_directory", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("users", sa.Column("scim_extension_role", sa.String(length=32), nullable=True))

    op.create_table(
        "scim_groups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scim_groups_organization_id", "scim_groups", ["organization_id"])
    op.create_index(
        "uq_scim_groups_org_external_id",
        "scim_groups",
        ["organization_id", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )

    op.create_table(
        "scim_group_members",
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["scim_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id", "user_id"),
    )
    op.create_index("ix_scim_group_members_user_id", "scim_group_members", ["user_id"])

    op.create_table(
        "scim_group_mappings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("mapping_kind", sa.String(length=32), nullable=False),
        sa.Column("hub_role", sa.String(length=32), nullable=True),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.CheckConstraint(
            "(mapping_kind = 'hub_role' AND hub_role IS NOT NULL AND project_id IS NULL) "
            "OR (mapping_kind = 'project' AND project_id IS NOT NULL AND hub_role IS NULL)",
            name="ck_scim_group_mappings_kind",
        ),
        sa.ForeignKeyConstraint(["group_id"], ["scim_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scim_group_mappings_organization_id", "scim_group_mappings", ["organization_id"])
    op.create_index("ix_scim_group_mappings_group_id", "scim_group_mappings", ["group_id"])

    op.add_column(
        "user_project_memberships",
        sa.Column("via_scim_group_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        "fk_user_project_memberships_via_scim_group",
        "user_project_memberships",
        "scim_groups",
        ["via_scim_group_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_user_project_memberships_via_scim_group", "user_project_memberships", type_="foreignkey")
    op.drop_column("user_project_memberships", "via_scim_group_id")
    op.drop_index("ix_scim_group_mappings_group_id", table_name="scim_group_mappings")
    op.drop_index("ix_scim_group_mappings_organization_id", table_name="scim_group_mappings")
    op.drop_table("scim_group_mappings")
    op.drop_index("ix_scim_group_members_user_id", table_name="scim_group_members")
    op.drop_table("scim_group_members")
    op.drop_index("uq_scim_groups_org_external_id", table_name="scim_groups")
    op.drop_index("ix_scim_groups_organization_id", table_name="scim_groups")
    op.drop_table("scim_groups")
    op.drop_column("users", "scim_extension_role")
    op.drop_column("organizations", "ldap_directory")
