"""SAML NameID on users (Enterprise SSO).

Revision ID: 013_saml_nameid
Revises: 012_pw_reset_eval_org
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "013_saml_nameid"
down_revision: Union[str, None] = "012_pw_reset_eval_org"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("saml_name_id", sa.String(length=512), nullable=True))
    op.create_index("ix_users_saml_name_id", "users", ["saml_name_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_saml_name_id", table_name="users")
    op.drop_column("users", "saml_name_id")
