"""Benchmark presets; usage_events.organization_id for per-org analytics.

Revision ID: 017_benchmark_presets_usage_org
Revises: 016_governance_mt
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "017_benchmark_presets_usage_org"
down_revision: Union[str, None] = "016_governance_mt"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "usage_events",
        sa.Column("organization_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        "usage_events_organization_id_fkey",
        "usage_events",
        "organizations",
        ["organization_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_usage_events_organization_id", "usage_events", ["organization_id"])

    op.create_table(
        "benchmark_presets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=True),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("preset_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_benchmark_presets_org", "benchmark_presets", ["organization_id"])
    op.create_index(
        "ix_benchmark_presets_slug_global",
        "benchmark_presets",
        ["slug"],
        unique=True,
        postgresql_where=sa.text("organization_id IS NULL"),
    )
    op.create_index(
        "ix_benchmark_presets_org_slug",
        "benchmark_presets",
        ["organization_id", "slug"],
        unique=True,
        postgresql_where=sa.text("organization_id IS NOT NULL"),
    )

    # sa.text() treats ":name" as bind parameters — JSON "key":null becomes ":null". Escape ":null"
    # → "\:null" so emitted SQL is valid JSON for Postgres (see SQLAlchemy text() colon escaping).
    _seed_benchmark_presets_sql = """
            INSERT INTO benchmark_presets (id, organization_id, slug, name, description, preset_config)
            VALUES
            (
              gen_random_uuid()::text,
              NULL,
              'helm-classification',
              'HELM-style classification',
              'Accuracy / macro-F1-oriented preset for classification benchmarks.',
              '{"default_metrics":{"accuracy":null,"macro_f1":null},"tags":["classification","helm"]}'::jsonb
            ),
            (
              gen_random_uuid()::text,
              NULL,
              'rag-retrieval',
              'RAG retrieval quality',
              'nDCG@k / recall@k style retrieval evaluation defaults.',
              '{"default_metrics":{"ndcg_at_10":null,"recall_at_5":null},"tags":["rag","retrieval"]}'::jsonb
            ),
            (
              gen_random_uuid()::text,
              NULL,
              'safety-policy',
              'Safety / policy violations',
              'Probe refusal rates and policy violation counts.',
              '{"default_metrics":{"violation_rate":null,"refusal_rate":null},"tags":["safety"]}'::jsonb
            ),
            (
              gen_random_uuid()::text,
              NULL,
              'latency-cost',
              'Latency & cost envelope',
              'Track tokens, latency p95, and estimated cost fields.',
              '{"default_metrics":{"latency_ms_p95":null,"tokens_total":null,"cost_usd_estimate":null},"tags":["ops"]}'::jsonb
            )
            """
    op.execute(sa.text(_seed_benchmark_presets_sql.replace(":null", r"\:null")))


def downgrade() -> None:
    op.drop_index("ix_benchmark_presets_org_slug", table_name="benchmark_presets")
    op.drop_index("ix_benchmark_presets_slug_global", table_name="benchmark_presets")
    op.drop_index("ix_benchmark_presets_org", table_name="benchmark_presets")
    op.drop_table("benchmark_presets")

    op.drop_index("ix_usage_events_organization_id", table_name="usage_events")
    op.drop_constraint("usage_events_organization_id_fkey", "usage_events", type_="foreignkey")
    op.drop_column("usage_events", "organization_id")
