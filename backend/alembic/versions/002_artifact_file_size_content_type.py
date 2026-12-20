"""Add file_size and content_type to artifact_assets (C1 file upload).

Revision ID: 002_artifact_upload
Revises: 001_core_registry
Create Date: 2025-03-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002_artifact_upload"
down_revision: Union[str, None] = "001_core_registry"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("artifact_assets", sa.Column("file_size", sa.Integer(), nullable=True))
    op.add_column("artifact_assets", sa.Column("content_type", sa.String(128), nullable=True))


def downgrade() -> None:
    op.drop_column("artifact_assets", "content_type")
    op.drop_column("artifact_assets", "file_size")
