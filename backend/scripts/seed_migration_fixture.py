#!/usr/bin/env python3
"""Seed representative catalogue rows for the CI migration round-trip gate.

Creates at least one asset of each of the seven catalogue types, each with a
version, covering every content_kind, plus one archived asset and one legal hold.

Usage from the repository root:
  python backend/scripts/seed_migration_fixture.py
  python backend/scripts/seed_migration_fixture.py --verify

The API image copies the backend tree to /app, so the same file is
/app/scripts/seed_migration_fixture.py inside a running api container.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text

PHASE0_HEAD = "023_model_is_public"
DEFAULT_MANIFEST = Path(
    os.environ.get(
        "MIGRATION_FIXTURE_MANIFEST",
        "/tmp/aihub_migration_fixture_manifest.json",
    )
)


def _sync_url(raw: str) -> str:
    return (
        raw.replace("postgresql+asyncpg://", "postgresql+psycopg://")
        .replace("postgresql://", "postgresql+psycopg://")
    )


def _uid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


def seed(conn, manifest_path: Path) -> dict:
    suffix = _uid()[:10]
    org_id = str(uuid.uuid4())
    hold_target_id = str(uuid.uuid4())
    artifact_id = str(uuid.uuid4())

    ids = {
        "org_id": org_id,
        "suffix": suffix,
        "assets": {},
        "versions": {},
        "archived_asset_id": None,
        "legal_hold_id": None,
        "legal_hold_resource_id": hold_target_id,
        "content_kinds_seeded": [],
    }

    conn.execute(
        text(
            """
            INSERT INTO organizations (id, name, slug, created_at, updated_at)
            VALUES (:id, :name, :slug, :ts, :ts)
            """
        ),
        {
            "id": org_id,
            "name": f"mig-fixture-org-{suffix}",
            "slug": f"mig-fix-{suffix}",
            "ts": _now(),
        },
    )

    # --- artifact (uploaded) — parent storage_path so 028 backfill recovers ---
    conn.execute(
        text(
            """
            INSERT INTO artifact_assets (
                id, name, description, organization_id, tags, type,
                storage_path, file_size, content_type,
                approval_status, export_controlled, created_at, updated_at
            ) VALUES (
                :id, :name, 'fixture artifact', :org, '[]'::jsonb, 'weights',
                :path, 12, 'application/octet-stream',
                'approved', false, :ts, :ts
            )
            """
        ),
        {
            "id": artifact_id,
            "name": f"mig-artifact-{suffix}",
            "org": org_id,
            "path": f"fixtures/artifacts/{artifact_id}/weights.bin",
            "ts": _now(),
        },
    )
    av_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO artifact_versions (
                id, artifact_id, version, content_kind, storage_path,
                file_size, content_type, lifecycle_status, created_at, updated_at
            ) VALUES (
                :id, :aid, '1.0', 'uploaded', :path,
                12, 'application/octet-stream', 'draft', :ts, :ts
            )
            """
        ),
        {
            "id": av_id,
            "aid": artifact_id,
            "path": f"fixtures/artifacts/{artifact_id}/weights.bin",
            "ts": _now(),
        },
    )
    ids["assets"]["artifact"] = artifact_id
    ids["versions"]["artifact"] = av_id
    ids["content_kinds_seeded"].append("uploaded")

    # --- model (external_uri) + model (artifact_ref) ---
    model_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO model_assets (
                id, name, description, organization_id, tags,
                approval_status, export_controlled, is_public, created_at, updated_at
            ) VALUES (
                :id, :name, 'fixture model', :org, '[]'::jsonb,
                'approved', false, false, :ts, :ts
            )
            """
        ),
        {"id": model_id, "name": f"mig-model-{suffix}", "org": org_id, "ts": _now()},
    )
    mv_ext = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO model_versions (
                id, model_id, version, metadata, content_kind, external_uri,
                lifecycle_status, created_at, updated_at
            ) VALUES (
                :id, :mid, '1.0',
                '{"note": "fixture", "artifact_uri": "s3://mig-fixture/models/weights.bin"}'::jsonb,
                'external_uri', 's3://mig-fixture/models/weights.bin',
                'draft', :ts, :ts
            )
            """
        ),
        {"id": mv_ext, "mid": model_id, "ts": _now()},
    )
    mv_ref = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO model_versions (
                id, model_id, version, metadata, content_kind, artifact_id,
                lifecycle_status, created_at, updated_at
            ) VALUES (
                :id, :mid, '1.1-ref',
                CAST(:meta AS jsonb),
                'artifact_ref', :aid, 'draft', :ts, :ts
            )
            """
        ),
        {
            "id": mv_ref,
            "mid": model_id,
            "aid": artifact_id,
            "meta": json.dumps({"note": "artifact_ref", "artifact_id": artifact_id}),
            "ts": _now(),
        },
    )
    ids["assets"]["model"] = model_id
    ids["versions"]["model"] = mv_ext
    ids["versions"]["model_artifact_ref"] = mv_ref
    ids["content_kinds_seeded"].extend(["external_uri", "artifact_ref"])

    # --- dataset (uploaded) — also the legal-hold target ---
    dataset_id = hold_target_id
    conn.execute(
        text(
            """
            INSERT INTO dataset_assets (
                id, name, description, organization_id, tags,
                approval_status, export_controlled, created_at, updated_at
            ) VALUES (
                :id, :name, 'fixture dataset', :org, '[]'::jsonb,
                'approved', false, :ts, :ts
            )
            """
        ),
        {"id": dataset_id, "name": f"mig-dataset-{suffix}", "org": org_id, "ts": _now()},
    )
    dv_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO dataset_versions (
                id, dataset_id, version, content_kind, storage_path,
                file_size, content_type, lifecycle_status, created_at, updated_at
            ) VALUES (
                :id, :did, '1.0', 'uploaded', :path,
                64, 'text/csv', 'draft', :ts, :ts
            )
            """
        ),
        {
            "id": dv_id,
            "did": dataset_id,
            "path": f"fixtures/datasets/{dataset_id}/rows.csv",
            "ts": _now(),
        },
    )
    ids["assets"]["dataset"] = dataset_id
    ids["versions"]["dataset"] = dv_id

    # --- prompt (inline) ---
    prompt_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO prompt_assets (
                id, name, description, organization_id, tags,
                approval_status, export_controlled, created_at, updated_at
            ) VALUES (
                :id, :name, 'fixture prompt', :org, '[]'::jsonb,
                'approved', false, :ts, :ts
            )
            """
        ),
        {"id": prompt_id, "name": f"mig-prompt-{suffix}", "org": org_id, "ts": _now()},
    )
    pv_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO prompt_versions (
                id, prompt_id, version, template, content_kind, inline_content,
                lifecycle_status, created_at, updated_at
            ) VALUES (
                :id, :pid, '1.0', 'Hello {{ name }}', 'inline', 'Hello {{ name }}',
                'draft', :ts, :ts
            )
            """
        ),
        {"id": pv_id, "pid": prompt_id, "ts": _now()},
    )
    ids["assets"]["prompt"] = prompt_id
    ids["versions"]["prompt"] = pv_id
    ids["content_kinds_seeded"].append("inline")

    # --- application (endpoint) + application (none) via second tool pair ---
    app_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO application_assets (
                id, name, description, organization_id, tags, metadata,
                approval_status, export_controlled, created_at, updated_at
            ) VALUES (
                :id, :name, 'fixture app', :org, '[]'::jsonb,
                '{"endpoint": "https://apps.example.test/v1"}'::jsonb,
                'approved', false, :ts, :ts
            )
            """
        ),
        {"id": app_id, "name": f"mig-app-{suffix}", "org": org_id, "ts": _now()},
    )
    appv_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO application_versions (
                id, application_id, version, content_kind, endpoint_url,
                lifecycle_status, created_at, updated_at
            ) VALUES (
                :id, :aid, '1.0', 'endpoint', 'https://apps.example.test/v1',
                'draft', :ts, :ts
            )
            """
        ),
        {"id": appv_id, "aid": app_id, "ts": _now()},
    )
    ids["assets"]["application"] = app_id
    ids["versions"]["application"] = appv_id
    ids["content_kinds_seeded"].append("endpoint")

    # --- tool (none) ---
    tool_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO tool_assets (
                id, name, description, organization_id, tags, metadata,
                approval_status, export_controlled, created_at, updated_at
            ) VALUES (
                :id, :name, 'fixture tool', :org, '[]'::jsonb, '{}'::jsonb,
                'approved', false, :ts, :ts
            )
            """
        ),
        {"id": tool_id, "name": f"mig-tool-{suffix}", "org": org_id, "ts": _now()},
    )
    toolv_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO tool_versions (
                id, tool_id, version, content_kind,
                lifecycle_status, created_at, updated_at
            ) VALUES (
                :id, :tid, '1.0', 'none', 'draft', :ts, :ts
            )
            """
        ),
        {"id": toolv_id, "tid": tool_id, "ts": _now()},
    )
    ids["assets"]["tool"] = tool_id
    ids["versions"]["tool"] = toolv_id
    ids["content_kinds_seeded"].append("none")

    # --- module (uploaded) ---
    module_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO module_assets (
                id, name, description, organization_id, tags, visibility,
                created_at, updated_at
            ) VALUES (
                :id, :name, 'fixture module', :org, '[]'::jsonb, 'private',
                :ts, :ts
            )
            """
        ),
        {"id": module_id, "name": f"mig-module-{suffix}", "org": org_id, "ts": _now()},
    )
    modv_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO module_versions (
                id, module_id, version, content_kind, storage_path,
                file_size, content_type, publish_status, lifecycle_status,
                created_at, updated_at
            ) VALUES (
                :id, :mid, '1.0.0', 'uploaded', :path,
                32, 'application/gzip', 'pending_approval', 'draft',
                :ts, :ts
            )
            """
        ),
        {
            "id": modv_id,
            "mid": module_id,
            "path": f"fixtures/modules/{module_id}/pkg.tgz",
            "ts": _now(),
        },
    )
    ids["assets"]["module"] = module_id
    ids["versions"]["module"] = modv_id

    # --- archived asset (separate model) ---
    archived_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO model_assets (
                id, name, description, organization_id, tags,
                approval_status, export_controlled, is_public,
                archived_at, archive_reason, created_at, updated_at
            ) VALUES (
                :id, :name, 'archived fixture', :org, '[]'::jsonb,
                'approved', false, false,
                :ts, 'migration fixture', :ts, :ts
            )
            """
        ),
        {
            "id": archived_id,
            "name": f"mig-archived-{suffix}",
            "org": org_id,
            "ts": _now(),
        },
    )
    ids["archived_asset_id"] = archived_id

    # --- legal hold on the dataset ---
    hold_id = str(uuid.uuid4())
    conn.execute(
        text(
            """
            INSERT INTO legal_holds (
                id, organization_id, scope_type, resource_type, resource_id,
                reason, active, created_at
            ) VALUES (
                :id, :org, 'resource', 'dataset', :rid,
                'migration fixture hold', true, :ts
            )
            """
        ),
        {"id": hold_id, "org": org_id, "rid": dataset_id, "ts": _now()},
    )
    ids["legal_hold_id"] = hold_id

    required_kinds = {
        "none",
        "uploaded",
        "external_uri",
        "artifact_ref",
        "inline",
        "endpoint",
    }
    missing_kinds = required_kinds - set(ids["content_kinds_seeded"])
    if missing_kinds:
        raise RuntimeError(f"Seed missed content_kinds: {sorted(missing_kinds)}")

    manifest_path.write_text(json.dumps(ids, indent=2, sort_keys=True))
    print(f"seeded migration fixture → {manifest_path}")
    print(json.dumps({"assets": ids["assets"], "kinds": ids["content_kinds_seeded"]}, indent=2))
    return ids


def verify(conn, manifest_path: Path) -> None:
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    ids = json.loads(manifest_path.read_text())

    org = conn.execute(
        text("SELECT 1 FROM organizations WHERE id = :id"),
        {"id": ids["org_id"]},
    ).fetchone()
    if not org:
        raise AssertionError(f"organization {ids['org_id']} missing after round-trip")

    asset_tables = {
        "model": "model_assets",
        "dataset": "dataset_assets",
        "prompt": "prompt_assets",
        "application": "application_assets",
        "tool": "tool_assets",
        "artifact": "artifact_assets",
        "module": "module_assets",
    }
    for kind, table in asset_tables.items():
        asset_id = ids["assets"][kind]
        row = conn.execute(
            text(f"SELECT 1 FROM {table} WHERE id = :id"),
            {"id": asset_id},
        ).fetchone()
        if not row:
            raise AssertionError(f"{kind} asset {asset_id} missing after round-trip")

    # Version tables that survive the Phase 0 downgrade keep their rows.
    durable_versions = {
        "model": ("model_versions", ids["versions"]["model"]),
        "dataset": ("dataset_versions", ids["versions"]["dataset"]),
        "prompt": ("prompt_versions", ids["versions"]["prompt"]),
        "module": ("module_versions", ids["versions"]["module"]),
    }
    for label, (table, version_id) in durable_versions.items():
        row = conn.execute(
            text(f"SELECT content_kind FROM {table} WHERE id = :id"),
            {"id": version_id},
        ).fetchone()
        if not row:
            raise AssertionError(f"{label} version {version_id} missing after round-trip")

    # artifact/application/tool version tables are rebuilt; parent + backfill must exist.
    for kind, table, parent_col in (
        ("artifact", "artifact_versions", "artifact_id"),
        ("application", "application_versions", "application_id"),
        ("tool", "tool_versions", "tool_id"),
    ):
        count = conn.execute(
            text(f"SELECT count(*) FROM {table} WHERE {parent_col} = :id"),
            {"id": ids["assets"][kind]},
        ).scalar()
        if not count:
            raise AssertionError(
                f"{kind} versions missing after re-upgrade for asset {ids['assets'][kind]}"
            )

    archived = conn.execute(
        text("SELECT id FROM model_assets WHERE id = :id"),
        {"id": ids["archived_asset_id"]},
    ).fetchone()
    if not archived:
        raise AssertionError("archived fixture asset missing after round-trip")
    # archived_at values are cleared by 027 downgrade (column drop). The asset
    # identity must survive; schema check asserts the columns exist again.

    # Model location sweep (030) must recover URI / artifact_ref from metadata.
    ext = conn.execute(
        text(
            "SELECT content_kind, external_uri FROM model_versions WHERE id = :id"
        ),
        {"id": ids["versions"]["model"]},
    ).fetchone()
    if not ext or ext[0] != "external_uri" or not ext[1]:
        raise AssertionError(
            f"model external_uri version not recovered by 030: {ext}"
        )
    ref = conn.execute(
        text(
            "SELECT content_kind, artifact_id FROM model_versions WHERE id = :id"
        ),
        {"id": ids["versions"]["model_artifact_ref"]},
    ).fetchone()
    if not ref or ref[0] != "artifact_ref" or ref[1] != ids["assets"]["artifact"]:
        raise AssertionError(
            f"model artifact_ref version not recovered by 030: {ref}"
        )

    hold = conn.execute(
        text(
            "SELECT active FROM legal_holds WHERE id = :id"
        ),
        {"id": ids["legal_hold_id"]},
    ).fetchone()
    if not hold or hold[0] is not True:
        raise AssertionError("legal hold fixture missing or inactive after round-trip")

    print("migration fixture survived round-trip OK")
    print(json.dumps({"verified_assets": list(ids["assets"].keys())}, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Assert seeded rows survived the downgrade/upgrade round-trip",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="Path to the fixture manifest JSON",
    )
    args = parser.parse_args()

    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2

    engine = create_engine(_sync_url(raw), pool_pre_ping=True)
    with engine.begin() as conn:
        if args.verify:
            verify(conn, args.manifest)
        else:
            seed(conn, args.manifest)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"seed_migration_fixture FAILED: {exc}", file=sys.stderr)
        raise
