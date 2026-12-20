"""Merge heads: organization IdP (020_organization_idp) + SCIM groups / LDAP (020_scim_groups_ldap_directory).

Revision ID: 021_merge_idp_scim_ldap_heads
Revises: 020_organization_idp, 020_scim_groups_ldap_directory
Create Date: 2026-05-09
"""

from typing import Sequence, Union

revision: str = "021_merge_idp_scim_ldap_heads"
down_revision: Union[str, tuple[str, ...], None] = ("020_organization_idp", "020_scim_groups_ldap_directory")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
