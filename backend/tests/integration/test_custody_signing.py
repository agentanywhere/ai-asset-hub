"""Integration: custody Ed25519 signing + well-known public key (R3).

Acceptance: sign a custody checksum, fetch ``/.well-known/hub-keys``, and verify
the signature with cryptography independently of ``app.core.signing``.
"""

from __future__ import annotations

import base64
import os
import subprocess
import uuid
from pathlib import Path

import httpx
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from httpx import ASGITransport

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PREV_HEAD = "034_storage_placement_custody"
THIS_REV = "035_version_custody_mode"

_VERSION_TABLES = (
    "model_versions",
    "dataset_versions",
    "prompt_versions",
    "module_versions",
    "artifact_versions",
    "application_versions",
    "tool_versions",
)


def _sync_url(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _run_alembic(*args: str, database_url: str) -> None:
    env = {**os.environ, "DATABASE_URL": database_url}
    subprocess.run(
        ["alembic", *args],
        cwd=str(BACKEND_ROOT),
        env=env,
        check=True,
    )


def _col_exists(cur, table: str, column: str) -> bool:
    cur.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    return cur.fetchone() is not None


def _database_url() -> str | None:
    raw = os.getenv("MIGRATION_TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    return raw.strip() if raw else None


def _count_metadata_overrides(cur) -> int:
    total = 0
    for table in _VERSION_TABLES:
        cur.execute(
            f"""
            SELECT COUNT(*) FROM {table}
            WHERE metadata ? 'custody_mode'
              AND metadata->>'custody_mode' IS NOT NULL
              AND btrim(metadata->>'custody_mode') <> ''
            """
        )
        total += int(cur.fetchone()[0])
    return total


def _verify_ed25519_independent(
    *,
    message: bytes,
    signature_b64: str,
    public_key_pem: str,
) -> None:
    """Pure cryptography verify — must not import app.core.signing helpers."""
    public = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    assert isinstance(public, Ed25519PublicKey)
    raw = base64.b64decode(signature_b64.encode("ascii"), validate=True)
    public.verify(raw, message)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_custody_sign_well_known_independent_verify(tmp_path, monkeypatch):
    from app.core import signing as signing_mod
    from app.core.config import get_settings
    from app.core.custody import sign_checksum
    import app.main as main_mod

    key_path = tmp_path / "hub_signing.pem"
    monkeypatch.setenv("HUB_SIGNING_KEY_PATH", str(key_path))
    for name in (
        "HUB_SIGNING_KEY_B64URL",
        "HUB_PUBLIC_KEY_B64URL",
        "HUB_SIGNING_KID",
    ):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    signing_mod.reset_hub_keys_for_tests()
    # Do not rebind app.main.settings — other tests monkeypatch app.core.config.settings.

    checksum = "a" * 64
    signature_b64, kid = sign_checksum(checksum)
    assert kid.startswith("hub-dev-")

    transport = ASGITransport(app=main_mod.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/.well-known/hub-keys")
    assert response.status_code == 200
    body = response.json()
    assert body["spec"] == "hub-keys/1"
    assert "issuer" in body
    assert isinstance(body["keys"], list) and len(body["keys"]) >= 1
    entry = next(k for k in body["keys"] if k["kid"] == kid)
    assert entry["algorithm"] == "ed25519"
    assert entry.get("publicKeyPem")
    assert entry.get("publicKeyB64Url")

    message = f"sha256:{checksum}".encode("utf-8")
    _verify_ed25519_independent(
        message=message,
        signature_b64=signature_b64,
        public_key_pem=entry["publicKeyPem"],
    )

    with pytest.raises(InvalidSignature):
        _verify_ed25519_independent(
            message=b"sha256:bbbb",
            signature_b64=signature_b64,
            public_key_pem=entry["publicKeyPem"],
        )


@pytest.mark.integration
def test_migration_035_custody_mode_upgrade_downgrade():
    """Upgrade on a populated DB; existing rows survive with null; downgrade reverses.

    The post-downgrade ``not _col_exists`` assertion is the reversible proof — if
    downgrade were a no-op, this test fails.
    """
    database_url = _database_url()
    if not database_url:
        pytest.skip("DATABASE_URL / MIGRATION_TEST_DATABASE_URL required")

    try:
        import psycopg
    except ImportError:
        pytest.skip("psycopg required")

    sync = _sync_url(database_url)

    def _restore_head() -> None:
        _run_alembic("upgrade", "head", database_url=database_url)

    try:
        _restore_head()
        _run_alembic("downgrade", PREV_HEAD, database_url=database_url)

        with psycopg.connect(sync) as conn:
            conn.autocommit = True
            with conn.cursor() as cur:
                preexisting_overrides = _count_metadata_overrides(cur)

                cur.execute("SELECT id FROM model_versions LIMIT 1")
                row = cur.fetchone()
                planted_id = None
                if row:
                    planted_id = row[0]
                    cur.execute(
                        """
                        UPDATE model_versions
                        SET metadata = COALESCE(metadata, '{}'::jsonb)
                            || jsonb_build_object(
                                'custody_mode', 'reference',
                                '_r3_marker', %s::text
                            )
                        WHERE id = %s
                        """,
                        (str(uuid.uuid4()), planted_id),
                    )

                overrides_before_upgrade = _count_metadata_overrides(cur)

                _run_alembic("upgrade", THIS_REV, database_url=database_url)

                for table in _VERSION_TABLES:
                    assert _col_exists(cur, table, "custody_mode"), f"missing on {table}"

                if planted_id:
                    cur.execute(
                        "SELECT custody_mode FROM model_versions WHERE id = %s",
                        (planted_id,),
                    )
                    assert cur.fetchone()[0] == "reference"
                else:
                    cur.execute(
                        """
                        SELECT COUNT(*) FROM model_versions
                        WHERE custody_mode IS NOT NULL
                        """
                    )
                    assert cur.fetchone()[0] == 0

                assert _col_exists(cur, "model_versions", "custody_mode")

                _run_alembic("downgrade", PREV_HEAD, database_url=database_url)

                for table in _VERSION_TABLES:
                    assert not _col_exists(cur, table, "custody_mode"), (
                        f"downgrade left custody_mode on {table}"
                    )

                print(
                    f"R3 metadata custody_mode overrides before upgrade: "
                    f"preexisting={preexisting_overrides}, "
                    f"including_planted={overrides_before_upgrade}"
                )
    finally:
        _restore_head()
