"""Sweep model_versions.metadata to populate content_kind / external_uri / artifact_id.

For every model_version that still has content_kind='none' and non-NULL metadata,
this migration inspects a prioritised list of metadata keys for URI-shaped values
or known artifact IDs and promotes the row to the appropriate content kind.

Key priority order (first match wins):
  artifact_uri, storage_uri, model_uri, uri, s3_uri, path, location, artifact_path

URI detection heuristics:
  - contains '://'
  - starts with '/'
  - starts with 's3.' (S3 path-style domain)

If the metadata dict contains an 'artifact_id' key whose value matches a row
in artifact_assets, the row is promoted to content_kind='artifact_ref' instead.
artifact_id check takes precedence over URI keys.

Metadata JSON is never modified by this migration.

Downgrade: resets content_kind → 'none' and clears external_uri / artifact_id for
all rows that were promoted by this sweep.  This is a lossy operation — the
original metadata values are preserved, so re-running upgrade() recovers the data.

Revision ID: 030_model_location_sweep
Revises:     029_application_tool_versions
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "030_model_location_sweep"
down_revision: Union[str, None] = "029_application_tool_versions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_URI_KEYS = [
    "artifact_uri",
    "storage_uri",
    "model_uri",
    "uri",
    "s3_uri",
    "path",
    "location",
    "artifact_path",
]


def _looks_like_uri(value: str) -> bool:
    return "://" in value or value.startswith("/") or value.startswith("s3.")


def upgrade() -> None:
    bind = op.get_bind()

    # Collect known artifact IDs for the artifact_ref check.
    artifact_ids: set = {
        row[0]
        for row in bind.execute(sa.text("SELECT id FROM artifact_assets")).fetchall()
    }

    # Only sweep rows that are still 'none' and have metadata.
    rows = bind.execute(sa.text(
        "SELECT id, metadata FROM model_versions"
        " WHERE content_kind = 'none' AND metadata IS NOT NULL"
    )).fetchall()

    swept = len(rows)
    ext_uri_updates: list = []
    artifact_ref_updates: list = []

    for row in rows:
        mv_id: str = row[0]
        metadata: dict = row[1]

        if not metadata or not isinstance(metadata, dict):
            continue

        # Check for artifact_id reference first.
        artifact_id_val = metadata.get("artifact_id")
        if artifact_id_val and isinstance(artifact_id_val, str) and artifact_id_val in artifact_ids:
            artifact_ref_updates.append({"id": mv_id, "artifact_id": artifact_id_val})
            continue

        # Walk URI key priority list.
        for key in _URI_KEYS:
            val = metadata.get(key)
            if val and isinstance(val, str) and _looks_like_uri(val):
                ext_uri_updates.append({"id": mv_id, "ext_uri": val})
                break

    if ext_uri_updates:
        bind.execute(
            sa.text(
                "UPDATE model_versions"
                " SET content_kind = 'external_uri', external_uri = :ext_uri"
                " WHERE id = :id"
            ),
            ext_uri_updates,
        )

    if artifact_ref_updates:
        bind.execute(
            sa.text(
                "UPDATE model_versions"
                " SET content_kind = 'artifact_ref', artifact_id = :artifact_id"
                " WHERE id = :id"
            ),
            artifact_ref_updates,
        )

    matched = len(ext_uri_updates) + len(artifact_ref_updates)
    print(
        f"[030] model_location_sweep: swept={swept},"
        f" matched={matched},"
        f" unmatched={swept - matched}"
        f" (external_uri={len(ext_uri_updates)},"
        f" artifact_ref={len(artifact_ref_updates)})"
    )


def downgrade() -> None:
    # Lossy: resets rows that were promoted to external_uri or artifact_ref back to
    # 'none'.  The source data lives in metadata, so upgrade() is idempotent and can
    # repopulate on the next forward run.
    op.execute(sa.text(
        "UPDATE model_versions"
        " SET content_kind = 'none', external_uri = NULL, artifact_id = NULL"
        " WHERE content_kind IN ('external_uri', 'artifact_ref')"
    ))
    print("[030] model_location_sweep downgrade: reset external_uri/artifact_ref rows to 'none' (lossy)")
