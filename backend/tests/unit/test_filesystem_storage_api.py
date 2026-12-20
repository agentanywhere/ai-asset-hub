"""API side of the filesystem backend: presigned routes, error handlers, readiness, startup checks.

Runs the real FastAPI app in-process (no lifespan, no database) against a real
store in a temporary directory.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

import app.core.storage.filesystem as fs_mod
from app.core.config import Settings, settings
from app.core.startup_checks import (
    assert_storage_configuration,
    collect_insecure_defaults,
    collect_placeholder_secrets,
    collect_storage_configuration_errors,
    validate_runtime_configuration,
)
from app.core.storage.filesystem import FilesystemBackend, presign_signature

pytestmark = pytest.mark.skipif(os.name != "posix", reason="the filesystem backend is POSIX only")


def _configure_filesystem(monkeypatch, root) -> None:
    """Select the filesystem backend on every live Settings object.

    Modules read either the import-time ``settings`` singleton or
    ``get_settings()``; another test may have cleared that cache, so patch both.
    """
    from app.core.config import get_settings

    for target in {id(settings): settings, id(get_settings()): get_settings()}.values():
        monkeypatch.setattr(target, "filesystem_root", str(root))
        monkeypatch.setattr(target, "filesystem_min_free_bytes", 0)
        monkeypatch.setattr(target, "default_storage_backend", "filesystem")


ROUTE = "/api/v1/storage/filesystem/object"


@pytest.fixture
def store(tmp_path: Path, monkeypatch) -> FilesystemBackend:
    root = tmp_path / "store"
    _configure_filesystem(monkeypatch, root)
    monkeypatch.setattr(settings, "api_public_url", "http://hub.test")
    backend = FilesystemBackend()
    backend.ensure_bucket()
    return backend


@pytest.fixture
def client() -> TestClient:
    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


def _path_and_query(url: str) -> str:
    parsed = urlparse(url)
    assert parsed.netloc == "hub.test"
    return f"{parsed.path}?{parsed.query}"


def _code(resp) -> str:
    return resp.json()["detail"]["code"]


class TestPresignedRoutes:
    def test_download_url_serves_bytes_and_refuses_put(self, store, client) -> None:
        payload = os.urandom(5000)
        store.put_object("models/m/versions/v/w.bin", __import__("io").BytesIO(payload), len(payload))
        url = _path_and_query(store.get_presigned_download_url("models/m/versions/v/w.bin", expires_seconds=60))
        got = client.get(url)
        assert got.status_code == 200
        assert got.content == payload
        assert got.headers["etag"] == f'"{hashlib.md5(payload).hexdigest()}"'
        assert got.headers["accept-ranges"] == "bytes"
        put = client.put(url, content=b"overwrite")
        assert put.status_code == 403 and _code(put) == "storage.presigned_url_invalid"
        assert b"".join(store.iter_object_chunks("models/m/versions/v/w.bin")) == payload

    def test_range_requests(self, store, client) -> None:
        import io

        payload = bytes(range(256))
        store.put_object("r", io.BytesIO(payload), len(payload))
        url = _path_and_query(store.get_presigned_download_url("r", expires_seconds=60))
        part = client.get(url, headers={"Range": "bytes=10-19"})
        assert part.status_code == 206
        assert part.content == payload[10:20]
        assert part.headers["content-range"] == "bytes 10-19/256"
        tail = client.get(url, headers={"Range": "bytes=-6"})
        assert tail.status_code == 206 and tail.content == payload[-6:]
        bad = client.get(url, headers={"Range": "bytes=256-"})
        assert bad.status_code == 416 and _code(bad) == "content.range_unsatisfiable"
        assert bad.headers["content-range"] == "bytes */256"

    def test_upload_url_stores_body_and_refuses_get(self, store, client) -> None:
        url = _path_and_query(store.get_presigned_upload_url("models/m/versions/v/up.bin", expires_seconds=60))
        body = os.urandom(70_000)
        put = client.put(url, content=body, headers={"Content-Type": "application/x-test"})
        assert put.status_code == 200, put.text
        assert put.headers["etag"] == f'"{hashlib.md5(body).hexdigest()}"'
        assert store.stat_object("models/m/versions/v/up.bin")[0] == len(body)
        get = client.get(url)
        assert get.status_code == 403
        assert b"".join(store.iter_object_chunks("models/m/versions/v/up.bin")) == body

    def test_url_is_bound_to_its_key(self, store, client) -> None:
        url = store.get_presigned_upload_url("models/a", expires_seconds=60)
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        forged = client.put(
            ROUTE, params={"key": "models/b", "expires": q["expires"], "signature": q["signature"]}, content=b"x"
        )
        assert forged.status_code == 403
        with pytest.raises(FileNotFoundError):
            store.stat_object("models/b")

    def test_expired_url_is_refused(self, store, client, monkeypatch) -> None:
        import io

        store.put_object("k", io.BytesIO(b"v"), 1)
        monkeypatch.setattr(fs_mod, "_now", lambda: 1_000.0)
        url = _path_and_query(store.get_presigned_download_url("k", expires_seconds=60))
        monkeypatch.setattr(fs_mod, "_now", lambda: 1_061.0)
        resp = client.get(url)
        assert resp.status_code == 403 and _code(resp) == "storage.presigned_url_expired"

    def test_missing_object_is_404(self, store, client) -> None:
        resp = client.get(_path_and_query(store.get_presigned_download_url("absent", expires_seconds=60)))
        assert resp.status_code == 404 and _code(resp) == "storage.object_not_found"

    def test_routes_are_inert_without_a_filesystem_store(self, client, monkeypatch) -> None:
        monkeypatch.setattr(settings, "filesystem_root", None)
        resp = client.get(ROUTE, params={"key": "k", "expires": 1, "signature": "0" * 64})
        assert resp.status_code == 404 and _code(resp) == "storage.filesystem_not_configured"

    def test_invalid_key_is_400_without_paths(self, store, client) -> None:
        exp = 4_000_000_000
        key = "a/../b"
        resp = client.get(ROUTE, params={"key": key, "expires": exp, "signature": "0" * 64})
        assert resp.status_code == 400
        assert _code(resp) == "storage.invalid_key"
        assert store.root not in resp.text

    def test_upload_larger_than_free_space_is_507(self, store, client, monkeypatch) -> None:
        monkeypatch.setattr(fs_mod, "_statvfs", lambda _p: SimpleNamespace(f_bavail=10, f_frsize=1))
        url = _path_and_query(store.get_presigned_upload_url("big", expires_seconds=60))
        resp = client.put(url, content=b"x" * 100)
        assert resp.status_code == 507 and _code(resp) == "storage.insufficient_space"
        assert store.root not in resp.text
        with pytest.raises(FileNotFoundError):
            store.stat_object("big")

    def test_short_body_never_replaces_an_existing_object(self, store, client) -> None:
        import io

        store.put_object("keep", io.BytesIO(b"original"), 8)
        url = _path_and_query(store.get_presigned_upload_url("keep", expires_seconds=60))

        def short_body():
            yield b"trunc"

        resp = client.put(url, content=short_body(), headers={"Content-Length": "50"})
        assert resp.status_code == 400 and _code(resp) == "storage.incomplete_body"
        assert b"".join(store.iter_object_chunks("keep")) == b"original"

    def test_signature_matches_documented_scheme(self, store) -> None:
        url = store.get_presigned_download_url("doc/key", expires_seconds=60)
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        assert q["signature"] == presign_signature("GET", "doc/key", int(q["expires"]))


class TestReadiness:
    @pytest.fixture
    def ready_client(self, client):
        from app.core.database import get_db
        from app.main import app

        class _Db:
            async def execute(self, _stmt):
                return None

        async def _fake_db():
            yield _Db()

        app.dependency_overrides[get_db] = _fake_db
        yield client
        app.dependency_overrides.pop(get_db, None)

    def test_s3_readiness_body_is_unchanged(self, ready_client, monkeypatch) -> None:
        monkeypatch.setattr(settings, "default_storage_backend", "s3")
        resp = ready_client.get("/api/health/ready")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ready", "database": "ok"}

    def test_filesystem_readiness_probes_the_store(self, store, ready_client) -> None:
        resp = ready_client.get("/api/health/ready")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ready", "database": "ok", "storage": "ok"}

    def test_filesystem_readiness_fails_when_the_store_is_gone(self, store, ready_client) -> None:
        os.rename(os.path.join(store.root, "objects"), os.path.join(store.root, "gone"))
        resp = ready_client.get("/api/health/ready")
        assert resp.status_code == 503
        assert resp.json()["detail"] == "storage_unavailable"
        assert store.root not in resp.text


def _settings(**kw) -> Settings:
    # Explicit values, so an ambient environment (the coverage job exports
    # MINIO_* credentials) cannot change what these tests see.
    base = dict(
        testing=False,
        debug=False,
        allow_insecure_defaults=False,
        default_storage_backend="s3",
        filesystem_root=None,
        minio_access_key="minioadmin",
        minio_secret_key="minioadmin",
    )
    base.update(kw)
    return Settings(**base)


class TestStartupConfiguration:
    def test_s3_deployments_are_not_checked(self) -> None:
        assert collect_storage_configuration_errors(_settings(default_storage_backend="s3")) == []

    def test_filesystem_without_root(self) -> None:
        errors = collect_storage_configuration_errors(_settings(default_storage_backend="filesystem"))
        assert len(errors) == 1 and "FILESYSTEM_ROOT" in errors[0]

    def test_relative_root(self) -> None:
        errors = collect_storage_configuration_errors(
            _settings(default_storage_backend="filesystem", filesystem_root="data/objects")
        )
        assert errors == ["FILESYSTEM_ROOT must be an absolute path (got 'data/objects')"]

    def test_root_slash(self) -> None:
        errors = collect_storage_configuration_errors(_settings(filesystem_root="/"))
        assert errors == ["FILESYSTEM_ROOT must not be the filesystem root '/'"]

    def test_bad_numbers(self) -> None:
        errors = collect_storage_configuration_errors(
            _settings(
                default_storage_backend="filesystem",
                filesystem_root="/data/objects",
                filesystem_min_free_bytes=-1,
                filesystem_temp_max_age_seconds=10,
            )
        )
        assert len(errors) == 2
        assert any("FILESYSTEM_MIN_FREE_BYTES" in e for e in errors)
        assert any("FILESYSTEM_TEMP_MAX_AGE_SECONDS" in e for e in errors)

    def test_valid_filesystem_configuration(self) -> None:
        cfg = _settings(default_storage_backend="filesystem", filesystem_root="/data/objects")
        assert collect_storage_configuration_errors(cfg) == []
        assert_storage_configuration(cfg)

    def test_refused_even_in_debug(self, monkeypatch, tmp_path) -> None:
        cfg = _settings(
            default_storage_backend="filesystem",
            debug=True,
            hub_signing_key_path=str(tmp_path / "k.pem"),
        )
        with pytest.raises(RuntimeError, match="invalid storage configuration: .*FILESYSTEM_ROOT"):
            validate_runtime_configuration(cfg)

    def test_unused_minio_defaults_are_not_offenders_on_filesystem(self) -> None:
        fs_cfg = _settings(
            default_storage_backend="filesystem",
            filesystem_root="/data/objects",
            minio_access_key="CHANGE_ME",
            minio_secret_key="CHANGE_ME",
        )
        assert "MINIO_ACCESS_KEY" not in collect_insecure_defaults(_settings(default_storage_backend="filesystem"))
        assert not {"MINIO_ACCESS_KEY", "MINIO_SECRET_KEY"} & set(collect_placeholder_secrets(fs_cfg))

    def test_minio_defaults_are_still_offenders_on_s3(self) -> None:
        assert {"MINIO_ACCESS_KEY", "MINIO_SECRET_KEY"} <= set(collect_insecure_defaults(_settings()))
        s3_cfg = _settings(minio_access_key="CHANGE_ME", minio_secret_key="CHANGE_ME")
        assert {"MINIO_ACCESS_KEY", "MINIO_SECRET_KEY"} <= set(collect_placeholder_secrets(s3_cfg))
