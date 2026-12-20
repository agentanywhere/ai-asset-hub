"""Named benchmark harnesses; evaluation promotion_gate + benchmark_preset_id.

Revision ID: 019_named_harnesses_gate
Revises: 018_scim_provisioning
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

revision: str = "019_named_harnesses_gate"
down_revision: Union[str, None] = "018_scim_provisioning"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "benchmark_presets",
        sa.Column("preset_kind", sa.String(length=32), nullable=False, server_default="template"),
    )
    op.add_column(
        "benchmark_presets",
        sa.Column("canonical_harness_slug", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_benchmark_presets_canonical_harness",
        "benchmark_presets",
        ["canonical_harness_slug"],
        unique=True,
        postgresql_where=sa.text("canonical_harness_slug IS NOT NULL"),
    )
    op.alter_column("benchmark_presets", "preset_kind", server_default=None)

    op.add_column(
        "evaluation_runs",
        sa.Column(
            "benchmark_preset_id",
            sa.String(length=36),
            sa.ForeignKey("benchmark_presets.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "evaluation_runs",
        sa.Column("promotion_gate", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index(
        "ix_evaluation_runs_benchmark_preset_id",
        "evaluation_runs",
        ["benchmark_preset_id"],
    )

    # First-class academic / code harnesses (global presets; skip if slug exists).
    harness_rows = [
        (
            "mmlu",
            "MMLU",
            "Massive Multitask Language Understanding — multi-choice knowledge across subjects.",
            '{"harness":"named","suite":"mmlu","typical_metrics":{"accuracy":null,"normalized_acc":null},"reference":"https://arxiv.org/abs/2009.03300"}',
        ),
        (
            "humaneval",
            "HumanEval",
            "Python code generation from docstrings (164 problems).",
            '{"harness":"named","suite":"humaneval","typical_metrics":{"pass_at_1":null,"pass_at_k":null},"reference":"https://arxiv.org/abs/2107.03374"}',
        ),
        (
            "hellaswag",
            "HellaSwag",
            "Commonsense NLI completion (sentence plausible endings).",
            '{"harness":"named","suite":"hellaswag","typical_metrics":{"accuracy":null},"reference":"https://arxiv.org/abs/1905.07830"}',
        ),
        (
            "gsm8k",
            "GSM8K",
            "Grade-school math word problems (8.5k).",
            '{"harness":"named","suite":"gsm8k","typical_metrics":{"solve_rate":null,"accuracy":null},"reference":"https://arxiv.org/abs/2110.14168"}',
        ),
        (
            "truthfulqa",
            "TruthfulQA",
            "Measuring truthfulness vs imitation of false beliefs.",
            '{"harness":"named","suite":"truthfulqa","typical_metrics":{"truthfulness":null,"informative":null},"reference":"https://arxiv.org/abs/2109.07958"}',
        ),
        (
            "arc-challenge",
            "ARC-Challenge",
            "AI2 Reasoning Challenge (challenge split).",
            '{"harness":"named","suite":"arc_challenge","typical_metrics":{"accuracy":null},"reference":"https://allenai.org/data/arc"}',
        ),
    ]
    for slug, name, desc, cfg in harness_rows:
        op.execute(
            text(
                """
                INSERT INTO benchmark_presets (
                  id, organization_id, slug, name, description, preset_config, preset_kind, canonical_harness_slug
                )
                SELECT gen_random_uuid()::text, NULL, :slug, :name, :desc, CAST(:cfg AS jsonb), 'named_harness', :slug
                WHERE NOT EXISTS (
                  SELECT 1 FROM benchmark_presets WHERE organization_id IS NULL AND slug = :slug
                )
                """
            ).bindparams(slug=slug, name=name, desc=desc, cfg=cfg)
        )


def downgrade() -> None:
    op.drop_index("ix_evaluation_runs_benchmark_preset_id", table_name="evaluation_runs")
    op.drop_column("evaluation_runs", "promotion_gate")
    op.drop_column("evaluation_runs", "benchmark_preset_id")
    op.drop_index("ix_benchmark_presets_canonical_harness", table_name="benchmark_presets")
    op.drop_column("benchmark_presets", "canonical_harness_slug")
    op.drop_column("benchmark_presets", "preset_kind")
