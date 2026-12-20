"""Password reset tokens and evaluation run organization scope.

Revision ID: 012_pw_reset_eval_org
Revises: 011_module_org_name
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "012_pw_reset_eval_org"
down_revision: Union[str, None] = "011_module_org_name"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"])

    op.add_column(
        "evaluation_runs",
        sa.Column("organization_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        "fk_evaluation_runs_organization_id",
        "evaluation_runs",
        "organizations",
        ["organization_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_evaluation_runs_organization_id", "evaluation_runs", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_runs_organization_id", table_name="evaluation_runs")
    op.drop_constraint("fk_evaluation_runs_organization_id", "evaluation_runs", type_="foreignkey")
    op.drop_column("evaluation_runs", "organization_id")

    op.drop_index("ix_password_reset_tokens_token_hash", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
