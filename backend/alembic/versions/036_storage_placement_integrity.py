"""Reject blank per-version storage placement values.

Revision ID: 036_storage_placement_integrity
Revises:     035_version_custody_mode
"""
from typing import Sequence, Union

from alembic import op

revision: str = "036_storage_placement_integrity"
down_revision: Union[str, None] = "035_version_custody_mode"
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


def _constraint_name(table: str) -> str:
    return f"ck_{table}_storage_placement_nonblank"


def upgrade() -> None:
    for table in _VERSION_TABLES:
        op.create_check_constraint(
            _constraint_name(table),
            table,
            """
            (storage_backend IS NULL OR btrim(storage_backend) <> '')
            AND (storage_bucket IS NULL OR btrim(storage_bucket) <> '')
            AND (storage_region IS NULL OR btrim(storage_region) <> '')
            """,
        )


def downgrade() -> None:
    for table in reversed(_VERSION_TABLES):
        op.drop_constraint(_constraint_name(table), table, type_="check")
