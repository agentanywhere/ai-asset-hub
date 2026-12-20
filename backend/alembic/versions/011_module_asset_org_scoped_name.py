"""Module names unique per organization (legacy null-org rows keep global unique name).

Revision ID: 011_module_org_name
Revises: 010_app_tool_tenant
"""
from typing import Sequence, Union

from alembic import op

revision: str = "011_module_org_name"
down_revision: Union[str, None] = "010_app_tool_tenant"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_module_assets_name", table_name="module_assets")
    op.create_index("ix_module_assets_name", "module_assets", ["name"], unique=False)
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_module_assets_org_name ON module_assets "
        "(organization_id, name) WHERE organization_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_module_assets_name_legacy ON module_assets (name) "
        "WHERE organization_id IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_module_assets_name_legacy")
    op.execute("DROP INDEX IF EXISTS uq_module_assets_org_name")
    op.drop_index("ix_module_assets_name", table_name="module_assets")
    op.create_index("ix_module_assets_name", "module_assets", ["name"], unique=True)
