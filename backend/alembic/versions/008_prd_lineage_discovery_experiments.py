"""Add model-card fields, app and tool facets, featured pins, lineage, projects, experiments and evaluations.

Revision ID: 008_prd_depth
Revises: 007_enterprise
Create Date: 2026-04-27
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "008_prd_depth"
down_revision: Union[str, None] = "007_enterprise"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("model_assets", sa.Column("model_card", postgresql.JSONB(astext_type=sa.Text()), nullable=True))

    for tbl in ("application_assets", "tool_assets"):
        op.add_column(tbl, sa.Column("task", sa.String(128), nullable=True))
        op.add_column(tbl, sa.Column("framework", sa.String(64), nullable=True))
        op.add_column(tbl, sa.Column("license", sa.String(128), nullable=True))
        op.add_column(tbl, sa.Column("status", sa.String(64), nullable=True))

    op.create_table(
        "featured_pins",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("asset_type", sa.String(32), nullable=False),
        sa.Column("asset_id", sa.String(36), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_featured_pins_asset_type_asset_id", "featured_pins", ["asset_type", "asset_id"], unique=True)
    op.create_index("ix_featured_pins_sort_order", "featured_pins", ["sort_order"])

    op.create_table(
        "asset_lineage_edges",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("from_asset_type", sa.String(32), nullable=False),
        sa.Column("from_asset_id", sa.String(36), nullable=False),
        sa.Column("to_asset_type", sa.String(32), nullable=False),
        sa.Column("to_asset_id", sa.String(36), nullable=False),
        sa.Column("relation", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_lineage_from", "asset_lineage_edges", ["from_asset_type", "from_asset_id"])
    op.create_index("ix_lineage_to", "asset_lineage_edges", ["to_asset_type", "to_asset_id"])

    op.create_table(
        "projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_projects_organization_id", "projects", ["organization_id"])
    op.create_index("ix_projects_org_slug", "projects", ["organization_id", "slug"], unique=True)

    op.create_table(
        "experiment_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("model_id", sa.String(36), sa.ForeignKey("model_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dataset_id", sa.String(36), sa.ForeignKey("dataset_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_experiment_runs_model_id", "experiment_runs", ["model_id"])
    op.create_index("ix_experiment_runs_project_id", "experiment_runs", ["project_id"])
    op.create_index("ix_experiment_runs_org_id", "experiment_runs", ["organization_id"])

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("benchmark_name", sa.String(255), nullable=True),
        sa.Column("model_id", sa.String(36), sa.ForeignKey("model_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dataset_id", sa.String(36), sa.ForeignKey("dataset_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("prompt_id", sa.String(36), sa.ForeignKey("prompt_assets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=True),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_evaluation_runs_model_id", "evaluation_runs", ["model_id"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_runs_model_id", "evaluation_runs")
    op.drop_table("evaluation_runs")

    op.drop_index("ix_experiment_runs_org_id", "experiment_runs")
    op.drop_index("ix_experiment_runs_project_id", "experiment_runs")
    op.drop_index("ix_experiment_runs_model_id", "experiment_runs")
    op.drop_table("experiment_runs")

    op.drop_index("ix_projects_org_slug", "projects")
    op.drop_index("ix_projects_organization_id", "projects")
    op.drop_table("projects")

    op.drop_index("ix_lineage_to", "asset_lineage_edges")
    op.drop_index("ix_lineage_from", "asset_lineage_edges")
    op.drop_table("asset_lineage_edges")

    op.drop_index("ix_featured_pins_sort_order", "featured_pins")
    op.drop_index("ix_featured_pins_asset_type_asset_id", "featured_pins")
    op.drop_table("featured_pins")

    for tbl in ("tool_assets", "application_assets"):
        op.drop_column(tbl, "status")
        op.drop_column(tbl, "license")
        op.drop_column(tbl, "framework")
        op.drop_column(tbl, "task")

    op.drop_column("model_assets", "model_card")
