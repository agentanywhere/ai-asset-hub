"""Add nullable custody_mode on all seven version tables.

Null means inherit the organisation / deployment default. Existing
``metadata.custody_mode`` overrides (if any) are copied into the column.

Revision ID: 035_version_custody_mode
Revises:     034_storage_placement_custody
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "035_version_custody_mode"
down_revision: Union[str, None] = "034_storage_placement_custody"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_VERSION_TABLES = (
    "model_versions",
    "dataset_versions",
    "prompt_versions",
    "module_versions",
    "artifact_versions",
    "application_versions",
    "tool_versions",
)


def upgrade() -> None:
    for table in _VERSION_TABLES:
        op.add_column(
            table,
            sa.Column("custody_mode", sa.String(length=16), nullable=True),
        )
        # Backfill from legacy metadata JSON when an override was stored there.
        op.execute(
            sa.text(
                f"""
                UPDATE {table}
                SET custody_mode = metadata->>'custody_mode'
                WHERE custody_mode IS NULL
                  AND metadata ? 'custody_mode'
                  AND metadata->>'custody_mode' IS NOT NULL
                  AND btrim(metadata->>'custody_mode') <> ''
                """
            )
        )


def downgrade() -> None:
    for table in reversed(_VERSION_TABLES):
        op.drop_column(table, "custody_mode")
