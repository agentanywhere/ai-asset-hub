"""Local-filesystem storage backend: real files in a temporary directory, no mocks of the filesystem.

Faults (a full disk, an I/O error, a crash mid-write) are injected at the
backend's own seams (``_os_write``, ``_os_fsync``, ``_statvfs``, the reader)
so every other system call runs for real.
"""
from __future__ import annotations

import errno
import hashlib
import io
import json
import os
import random
import stat
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

import app.core.storage.filesystem as fs_mod
from app.core.config import settings
from app.core.storage.base import (
    StorageBackend,
    StorageConfigurationError,
    StorageError,
    StorageInsufficientSpaceError,
    StorageInvalidKeyError,
    StorageInvalidRangeError,
    StorageObjectNotFoundError,
    StorageUnavailableError,
)
from app.core.storage.filesystem import (
    MAX_KEY_BYTES,
    FilesystemBackend,
    PresignedUrlError,
    decode_segment,
    encode_segment,
    key_from_relative_path,
    object_relative_path,
    presign_signature,
    validate_object_key,
    verify_presigned_request,
)
from tests.unit.test_storage_contract import StorageBackendConformanceSuite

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


# ---------------------------------------------------------------------------
# Helpers and fixtures
# ---------------------------------------------------------------------------


def _make_backend(root: Path, **kw) -> FilesystemBackend:
    kw.setdefault("min_free_bytes", 0)
    backend = FilesystemBackend(root=str(root), **kw)
    backend.ensure_bucket()
    return backend


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "store"


@pytest.fixture
def backend(root: Path) -> FilesystemBackend:
    return _make_backend(root)


def _internal_files(root: Path, prefix: str) -> list[str]:
    found = []
    for dirpath, _dirs, files in os.walk(root):
        found += [os.path.join(dirpath, f) for f in files if f.startswith(prefix)]
    return found


def _put(backend: FilesystemBackend, key: str, payload: bytes) -> None:
    backend.put_object(key, io.BytesIO(payload), len(payload))


def _get(backend: FilesystemBackend, key: str, **kw) -> bytes:
    return b"".join(backend.iter_object_chunks(key, **kw))


class _FailAfter(io.RawIOBase):
    """Return ``good`` and then raise ``exc``: an upstream that dies mid-upload."""

    def __init__(self, good: bytes, exc: BaseException) -> None:
        self._good = good
        self._pos = 0
        self._exc = exc

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if self._pos < len(self._good):
            n = len(self._good) - self._pos if size is None or size < 0 else size
            chunk = self._good[self._pos : self._pos + n]
            self._pos += len(chunk)
            return chunk
        raise self._exc


class _Trickle(io.RawIOBase):
    """Unknown-length stream that hands out at most ``step`` bytes per read."""

    def __init__(self, payload: bytes, step: int) -> None:
        self._payload = payload
        self._pos = 0
        self._step = step

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        n = self._step if size is None or size < 0 else min(size, self._step)
        chunk = self._payload[self._pos : self._pos + n]
        self._pos += len(chunk)
        return chunk


# ---------------------------------------------------------------------------
# Conformance with the shared seven-operation suite
# ---------------------------------------------------------------------------


class TestFilesystemConformance(StorageBackendConformanceSuite):
    @pytest.fixture
    def backend(self, root: Path) -> StorageBackend:
        return _make_backend(root)


# ---------------------------------------------------------------------------
# Key mapping
# ---------------------------------------------------------------------------

HOSTILE_KEYS = [
    "",
    "/etc/passwd",
    "a//b",
    "a/",
    "./a",
    "a/./b",
    "..",
    ".",
    "../outside",
    "a/../../outside",
    "a/b/..",
    "a\\b",
    "..\\..\\x",
    "a\x00b",
    "x" * (MAX_KEY_BYTES + 1),
    "\ud800",
]


class TestKeyValidation:
    @pytest.mark.parametrize("key", HOSTILE_KEYS, ids=lambda k: repr(k)[:40])
    def test_hostile_keys_are_refused_everywhere(self, backend: FilesystemBackend, key: str) -> None:
        with pytest.raises(StorageInvalidKeyError):
            validate_object_key(key)
        with pytest.raises(StorageInvalidKeyError):
            backend.put_object(key, io.BytesIO(b"x"), 1)
        with pytest.raises(StorageInvalidKeyError):
            backend.put_object_streaming(key, io.BytesIO(b"x"))
        with pytest.raises(StorageInvalidKeyError):
            backend.stat_object(key)
        with pytest.raises(StorageInvalidKeyError):
            backend.iter_object_chunks(key)
        with pytest.raises(StorageInvalidKeyError):
            backend.remove_object(key)
        with pytest.raises(StorageInvalidKeyError):
            backend.get_presigned_download_url(key)

    def test_non_string_key_is_refused(self) -> None:
        with pytest.raises(StorageInvalidKeyError):
            validate_object_key(None)  # type: ignore[arg-type]

    def test_key_at_the_length_limit_is_accepted(self, backend: FilesystemBackend) -> None:
        key = "/".join(["k" * 100] * 10) + "/" + "z" * (MAX_KEY_BYTES - 1010)
        assert len(key.encode()) == MAX_KEY_BYTES
        _put(backend, key, b"edge")
        assert _get(backend, key) == b"edge"

    def test_hub_shaped_key_maps_to_a_readable_path(self) -> None:
        key = "models/abc-123/versions/v1/weights.bin"
        assert object_relative_path(key) == "objects/models/abc-123/versions/v1/=weights.bin"

    def test_special_characters_are_escaped(self) -> None:
        assert encode_segment(".hidden") == "%2Ehidden"
        assert encode_segment("A b%=~") == "%41%20b%25%3D%7E"
        assert encode_segment("..x") == "%2E.x"
        assert encode_segment("é") == "%C3%A9"
        assert decode_segment("%2Ehidden") == ".hidden"

    def test_long_segment_falls_back_to_a_hash(self) -> None:
        long = "w" * 300
        encoded = encode_segment(long)
        assert encoded == "~" + hashlib.sha256(long.encode()).hexdigest()
        assert decode_segment(encoded) is None
        assert key_from_relative_path(object_relative_path(f"a/{long}")) is None
        assert encode_segment("é" * 70).startswith("~")  # 420 encoded bytes

    def test_key_from_relative_path_rejects_non_data_files(self) -> None:
        assert key_from_relative_path("objects/a/.meta-b") is None
        assert key_from_relative_path("other/=b") is None
        assert key_from_relative_path("=b") is None


def _random_key(rng: random.Random) -> str:
    alphabet = (
        "abcXYZ019._-%=~ +#?&@!$'()*,;:[]{}|^`\"<>"
        "\t\n\x01\x7f"
        "éÉßİıΣσς中文🙂́ "
    )
    segments = []
    for _ in range(rng.randint(1, 5)):
        length = rng.choice([1, 2, 3, 5, 8, 20, 90, 130])
        seg = "".join(rng.choice(alphabet) for _ in range(length))
        if rng.random() < 0.15:
            seg = rng.choice([".", ".."]) + seg
        segments.append(seg)
    return "/".join(segments)


class TestKeyMappingProperties:
    def test_random_keys_stay_inside_round_trip_and_never_collide(self, tmp_path: Path) -> None:
        rng = random.Random(20261021)
        root = str(tmp_path)
        seen: dict[str, str] = {}
        folded: dict[str, str] = {}
        checked = 0
        for _ in range(4000):
            key = _random_key(rng)
            try:
                validate_object_key(key)
            except StorageInvalidKeyError:
                segments = key.split("/")
                assert len(key.encode("utf-8")) > MAX_KEY_BYTES or any(p in {".", ".."} for p in segments)
                continue
            rel = object_relative_path(key)
            parts = rel.split("/")
            assert all(p not in {"", ".", ".."} for p in parts), rel
            assert all(len(p.encode()) <= 255 for p in parts), rel
            assert "\\" not in rel and "\x00" not in rel
            full = os.path.normpath(os.path.join(root, rel))
            assert os.path.commonpath([full, root]) == root
            decoded = key_from_relative_path(rel)
            assert decoded in (key, None)
            if decoded is None:
                assert any(p.lstrip("=").startswith("~") for p in parts[1:])
            assert seen.setdefault(rel, key) == key, f"collision: {key!r} vs {seen[rel]!r}"
            # Case-insensitive volumes (macOS, Windows shares) must not collide either.
            assert folded.setdefault(rel.lower(), key) == key, f"case collision: {key!r}"
            checked += 1
        assert checked > 3000

    def test_dir_and_leaf_names_never_clash(self, backend: FilesystemBackend) -> None:
        _put(backend, "a", b"leaf")
        _put(backend, "a/b", b"nested")
        _put(backend, "=a", b"equals")
        _put(backend, "~x", b"tilde")
        assert _get(backend, "a") == b"leaf"
        assert _get(backend, "a/b") == b"nested"
        assert _get(backend, "=a") == b"equals"
        assert _get(backend, "~x") == b"tilde"

    def test_keys_differing_only_in_case_are_distinct_objects(self, backend: FilesystemBackend) -> None:
        _put(backend, "dir/Model.bin", b"upper")
        _put(backend, "dir/model.bin", b"lower")
        assert _get(backend, "dir/Model.bin") == b"upper"
        assert _get(backend, "dir/model.bin") == b"lower"

    def test_hashed_segments_store_and_record_the_key(self, backend: FilesystemBackend, root: Path) -> None:
        k1 = "x/" + "q" * 250 + "1"
        k2 = "x/" + "q" * 250 + "2"
        _put(backend, k1, b"one")
        _put(backend, k2, b"two")
        assert _get(backend, k1) == b"one"
        assert _get(backend, k2) == b"two"
        metas = _internal_files(root, ".meta-")
        recorded = {json.loads(Path(m).read_text())["key"] for m in metas}
        assert {k1, k2} <= recorded


# ---------------------------------------------------------------------------
# Root creation, adoption, permissions
# ---------------------------------------------------------------------------


class TestRootAndPermissions:
    def test_created_root_layout_and_modes(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "models/m/versions/v/file.bin", b"data")
        assert stat.S_IMODE(root.stat().st_mode) == 0o700
        assert stat.S_IMODE((root / "objects").stat().st_mode) == 0o700
        data = root / "objects/models/m/versions/v/=file.bin"
        assert data.read_bytes() == b"data"
        assert stat.S_IMODE(data.stat().st_mode) & 0o077 == 0
        assert stat.S_IMODE(data.stat().st_mode) & 0o600 == 0o600
        meta = root / "objects/models/m/versions/v/.meta-file.bin"
        assert stat.S_IMODE(meta.stat().st_mode) & 0o077 == 0
        for d in ("models", "models/m", "models/m/versions", "models/m/versions/v"):
            assert stat.S_IMODE((root / "objects" / d).stat().st_mode) == 0o700
        marker = json.loads((root / "aihub-store.json").read_text())
        assert marker["format"] == 1

    def test_existing_loose_root_owned_by_us_is_tightened(self, tmp_path: Path) -> None:
        root = tmp_path / "loose"
        root.mkdir(mode=0o755)
        os.chmod(root, 0o755)
        _make_backend(root)
        assert stat.S_IMODE(root.stat().st_mode) == 0o700

    def test_fresh_volume_with_lost_and_found_is_adopted(self, tmp_path: Path) -> None:
        root = tmp_path / "vol"
        (root / "lost+found").mkdir(parents=True)
        backend = _make_backend(root)
        _put(backend, "k", b"v")

    def test_foreign_non_empty_directory_is_refused(self, tmp_path: Path) -> None:
        root = tmp_path / "home"
        root.mkdir()
        (root / "notes.txt").write_text("someone else's file")
        with pytest.raises(StorageConfigurationError, match="not an AI Asset Hub store"):
            _make_backend(root)
        assert (root / "notes.txt").read_text() == "someone else's file"
        assert not (root / "objects").exists()

    def test_marker_with_unknown_format_is_refused(self, tmp_path: Path) -> None:
        root = tmp_path / "future"
        root.mkdir()
        (root / "aihub-store.json").write_text(json.dumps({"format": 99}))
        with pytest.raises(StorageConfigurationError, match="format 99"):
            _make_backend(root)

    def test_unreadable_marker_is_refused(self, tmp_path: Path) -> None:
        root = tmp_path / "garbled"
        root.mkdir()
        (root / "aihub-store.json").write_text("{not json")
        with pytest.raises(StorageConfigurationError, match="unreadable"):
            _make_backend(root)

    def test_existing_store_is_reopened(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "persist", b"kept")
        fs_mod._INITIALISED_ROOTS.discard(backend.root)
        again = _make_backend(root)
        assert _get(again, "persist") == b"kept"

    @pytest.mark.parametrize("bad", ["relative/path", "", "   "])
    def test_root_must_be_absolute(self, bad: str) -> None:
        with pytest.raises(StorageConfigurationError):
            FilesystemBackend(root=bad)

    def test_root_slash_is_refused(self) -> None:
        with pytest.raises(StorageConfigurationError, match="'/'"):
            FilesystemBackend(root="/")

    def test_root_that_is_a_file_is_refused(self, tmp_path: Path) -> None:
        target = tmp_path / "file"
        target.write_text("x")
        with pytest.raises(StorageConfigurationError):
            FilesystemBackend(root=str(target), min_free_bytes=0).ensure_bucket()

    def test_negative_reserve_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(StorageConfigurationError, match="FILESYSTEM_MIN_FREE_BYTES"):
            FilesystemBackend(root=str(tmp_path / "r"), min_free_bytes=-1)

    def test_root_reached_through_an_operator_symlink_is_resolved(self, tmp_path: Path) -> None:
        real = tmp_path / "real"
        link = tmp_path / "link"
        link.symlink_to(real, target_is_directory=True)
        backend = _make_backend(link)
        assert backend.root == os.path.realpath(real)
        _put(backend, "k", b"v")
        assert (real / "objects" / "=k").read_bytes() == b"v"

    def test_operations_before_initialisation_fail_clearly(self, tmp_path: Path) -> None:
        backend = FilesystemBackend(root=str(tmp_path / "never"), min_free_bytes=0)
        with pytest.raises(StorageUnavailableError, match="missing"):
            backend.stat_object("k")
        (tmp_path / "never").mkdir()
        with pytest.raises(StorageUnavailableError, match="not initialised"):
            _put(backend, "k", b"v")

    def test_ensure_bucket_is_cheap_after_the_first_call(self, backend: FilesystemBackend, monkeypatch) -> None:
        calls = []
        monkeypatch.setattr(backend, "probe", lambda: calls.append(1))
        backend.ensure_bucket()
        backend.ensure_root()
        assert calls == []

    def test_health_check_reports_ok_and_fails_when_the_store_vanishes(
        self, backend: FilesystemBackend, root: Path
    ) -> None:
        report = backend.health_check()
        assert report["status"] == "ok" and report["free_bytes"] > 0
        assert _internal_files(root, ".probe-") == []
        os.rename(root / "objects", root / "moved")
        with pytest.raises(StorageUnavailableError):
            backend.health_check()


# ---------------------------------------------------------------------------
# Symbolic links inside the store
# ---------------------------------------------------------------------------


class TestSymlinkAttacks:
    def test_symlinked_directory_inside_root_is_refused(self, backend: FilesystemBackend, root: Path, tmp_path: Path) -> None:
        outside = tmp_path / "outside"
        outside.mkdir()
        (root / "objects" / "models").symlink_to(outside, target_is_directory=True)
        with pytest.raises(StorageConfigurationError, match="symbolic link"):
            _put(backend, "models/x", b"escape")
        with pytest.raises(StorageConfigurationError):
            backend.stat_object("models/x")
        with pytest.raises(StorageConfigurationError):
            backend.iter_object_chunks("models/x")
        with pytest.raises(StorageConfigurationError):
            backend.remove_object("models/x")
        assert list(outside.iterdir()) == []

    def test_symlinked_data_file_is_refused_and_target_untouched(
        self, backend: FilesystemBackend, root: Path, tmp_path: Path
    ) -> None:
        secret = tmp_path / "secret.txt"
        secret.write_text("do not serve me")
        (root / "objects" / "=leak").symlink_to(secret)
        with pytest.raises(StorageConfigurationError):
            backend.stat_object("leak")
        with pytest.raises(StorageConfigurationError):
            backend.iter_object_chunks("leak")
        with pytest.raises(StorageConfigurationError):
            backend.remove_object("leak")
        assert secret.read_text() == "do not serve me"

    def test_overwriting_a_planted_symlink_replaces_the_link_not_the_target(
        self, backend: FilesystemBackend, root: Path, tmp_path: Path
    ) -> None:
        secret = tmp_path / "secret.txt"
        secret.write_text("original")
        (root / "objects" / "=planted").symlink_to(secret)
        _put(backend, "planted", b"new bytes")
        assert secret.read_text() == "original"
        assert not (root / "objects" / "=planted").is_symlink()
        assert _get(backend, "planted") == b"new bytes"

    def test_symlinked_objects_directory_is_refused(self, tmp_path: Path) -> None:
        root = tmp_path / "s"
        backend = _make_backend(root)
        os.rename(root / "objects", tmp_path / "elsewhere")
        (root / "objects").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
        with pytest.raises(StorageConfigurationError):
            _put(backend, "k", b"v")

    def test_fifo_in_place_of_an_object_is_refused_without_blocking(self, backend: FilesystemBackend, root: Path) -> None:
        os.mkfifo(root / "objects" / "=pipe")
        with pytest.raises(StorageConfigurationError):
            backend.stat_object("pipe")
        with pytest.raises(StorageConfigurationError):
            backend.iter_object_chunks("pipe")
        with pytest.raises(StorageConfigurationError):
            backend.remove_object("pipe")


# ---------------------------------------------------------------------------
# Atomic, durable writes
# ---------------------------------------------------------------------------


class TestAtomicWrites:
    def test_crash_mid_stream_leaves_no_object_and_no_temp(self, backend: FilesystemBackend, root: Path) -> None:
        stream = _FailAfter(os.urandom(300_000), RuntimeError("upstream died"))
        with pytest.raises(RuntimeError, match="upstream died"):
            backend.put_object_streaming("models/a/v/crash.bin", stream, part_size=64 * 1024)
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("models/a/v/crash.bin")
        assert _internal_files(root, ".tmp-") == []
        assert _internal_files(root, "=") == []

    def test_crash_while_replacing_keeps_the_previous_object(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "k", b"previous good bytes")
        with pytest.raises(RuntimeError):
            backend.put_object_streaming("k", _FailAfter(b"partial", RuntimeError("boom")), part_size=4)
        assert _get(backend, "k") == b"previous good bytes"
        assert _internal_files(root, ".tmp-") == []

    def test_short_known_size_body_is_refused(self, backend: FilesystemBackend, root: Path) -> None:
        with pytest.raises(StorageUnavailableError, match="short read"):
            backend.put_object("k", io.BytesIO(b"abc"), 10)
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("k")
        assert _internal_files(root, ".tmp-") == []

    def test_put_object_reads_exactly_size_bytes(self, backend: FilesystemBackend) -> None:
        backend.put_object("k", io.BytesIO(b"abcdef"), 3)
        assert _get(backend, "k") == b"abc"

    def test_fsync_failure_aborts_the_write(self, backend: FilesystemBackend, root: Path, monkeypatch) -> None:
        def broken_fsync(fd: int) -> None:
            raise OSError(errno.EIO, "I/O error")

        monkeypatch.setattr(fs_mod, "_os_fsync", broken_fsync)
        with pytest.raises(StorageUnavailableError, match="EIO"):
            _put(backend, "k", b"v")
        monkeypatch.undo()
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("k")
        assert _internal_files(root, ".tmp-") == []

    def test_stale_temp_files_are_collected_by_age(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "d/live", b"x")
        d = root / "objects" / "d"
        old_tmp = d / ".tmp-aaaaaaaa"
        new_tmp = d / ".tmp-bbbbbbbb"
        orphan_meta = d / ".meta-gone"
        live_meta = d / ".meta-live"
        for p in (old_tmp, new_tmp, orphan_meta):
            p.write_bytes(b"junk")
        two_days_ago = fs_mod._now() - 2 * 86400
        for p in (old_tmp, orphan_meta, live_meta):
            os.utime(p, (two_days_ago, two_days_ago))
        assert backend.collect_stale_temp_files() == 2
        assert not old_tmp.exists() and not orphan_meta.exists()
        assert new_tmp.exists() and live_meta.exists()
        assert _get(backend, "d/live") == b"x"

    def test_startup_collects_stale_temps(self, root: Path) -> None:
        backend = _make_backend(root)
        stale = root / "objects" / ".tmp-cafecafe"
        stale.write_bytes(b"left by a crash")
        old = fs_mod._now() - 3 * 86400
        os.utime(stale, (old, old))
        fs_mod._INITIALISED_ROOTS.discard(backend.root)
        _make_backend(root)
        assert not stale.exists()

    def test_concurrent_writers_last_rename_wins_and_reads_are_never_torn(
        self, backend: FilesystemBackend, root: Path
    ) -> None:
        key = "models/m/versions/v/hot.bin"
        size = 256 * 1024
        payloads = {i: bytes([i]) * size for i in range(1, 9)}
        _put(backend, key, payloads[1])
        errors: list[BaseException] = []
        stop = threading.Event()

        def writer(i: int) -> None:
            try:
                for _ in range(6):
                    _put(backend, key, payloads[i])
            except BaseException as exc:  # pragma: no cover - surfaced below
                errors.append(exc)

        def reader() -> None:
            try:
                while not stop.is_set():
                    body = _get(backend, key, chunk_size=7919)
                    assert len(body) == size
                    assert body == bytes([body[0]]) * size, "torn read"
            except BaseException as exc:  # pragma: no cover - surfaced below
                errors.append(exc)

        readers = [threading.Thread(target=reader) for _ in range(3)]
        writers = [threading.Thread(target=writer, args=(i,)) for i in payloads]
        for t in readers + writers:
            t.start()
        for t in writers:
            t.join()
        stop.set()
        for t in readers:
            t.join()
        assert errors == []
        final = _get(backend, key)
        assert final in payloads.values()
        size_seen, etag = backend.stat_object(key)
        assert size_seen == size
        assert etag == hashlib.md5(final).hexdigest() or etag.startswith('W/"')
        assert _internal_files(root, ".tmp-") == []

    def test_concurrent_writers_to_distinct_keys_in_one_new_directory(self, backend: FilesystemBackend) -> None:
        errors: list[BaseException] = []

        def writer(i: int) -> None:
            try:
                _put(backend, f"fresh/dir/tree/{i}", str(i).encode())
            except BaseException as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
        for i in range(16):
            assert _get(backend, f"fresh/dir/tree/{i}") == str(i).encode()


# ---------------------------------------------------------------------------
# Streaming upload of unknown length
# ---------------------------------------------------------------------------


class TestStreaming:
    def test_unknown_length_stream_returns_size_and_sha256(self, backend: FilesystemBackend) -> None:
        payload = os.urandom(1_000_003)
        size, digest = backend.put_object_streaming("s/big.bin", _Trickle(payload, 4099), part_size=65536)
        assert size == len(payload)
        assert digest == hashlib.sha256(payload).hexdigest()
        assert _get(backend, "s/big.bin", chunk_size=100_000) == payload
        assert backend.stat_object("s/big.bin") == (len(payload), hashlib.md5(payload).hexdigest())

    def test_empty_stream(self, backend: FilesystemBackend) -> None:
        size, digest = backend.put_object_streaming("empty", io.BytesIO(b""))
        assert (size, digest) == (0, hashlib.sha256(b"").hexdigest())
        assert _get(backend, "empty") == b""
        assert list(backend.iter_object_chunks("empty", offset=0, length=0)) == []

    def test_default_part_size_comes_from_settings(self, backend: FilesystemBackend, monkeypatch) -> None:
        monkeypatch.setattr(settings, "content_upload_part_size_bytes", 3)
        size, _ = backend.put_object_streaming("p", io.BytesIO(b"abcdefgh"))
        assert size == 8

    def test_non_positive_part_size_is_refused(self, backend: FilesystemBackend) -> None:
        with pytest.raises(StorageConfigurationError):
            backend.put_object_streaming("p", io.BytesIO(b"x"), part_size=-1)

    def test_reader_returning_text_is_refused(self, backend: FilesystemBackend, root: Path) -> None:
        with pytest.raises(TypeError):
            backend.put_object_streaming("t", io.StringIO("text"))  # type: ignore[arg-type]
        assert _internal_files(root, ".tmp-") == []


# ---------------------------------------------------------------------------
# Ranged reads
# ---------------------------------------------------------------------------


class TestRangedReads:
    PAYLOAD = bytes(range(256)) * 4  # 1024 bytes

    @pytest.fixture
    def stored(self, backend: FilesystemBackend) -> FilesystemBackend:
        _put(backend, "r", self.PAYLOAD)
        return backend

    @pytest.mark.parametrize(
        ("offset", "length", "expected"),
        [
            (0, None, PAYLOAD),
            (0, 1, PAYLOAD[:1]),
            (1023, None, PAYLOAD[1023:]),
            (1023, 1, PAYLOAD[1023:]),
            (100, 50, PAYLOAD[100:150]),
            (1000, 500, PAYLOAD[1000:]),  # clamped at the end, as S3 does
            (0, 0, b""),
            (500, 0, b""),
            (5000, 0, b""),
        ],
    )
    def test_offsets_and_lengths(self, stored, offset, length, expected) -> None:
        for chunk_size in (1, 7, 1024, 8 * 1024 * 1024):
            got = b"".join(stored.iter_object_chunks("r", chunk_size=chunk_size, offset=offset, length=length))
            assert got == expected

    @pytest.mark.parametrize("offset", [1024, 1025, 10**9])
    def test_offset_at_or_past_the_end_is_unsatisfiable(self, stored, offset) -> None:
        with pytest.raises(StorageInvalidRangeError) as exc:
            stored.iter_object_chunks("r", offset=offset)
        assert isinstance(exc.value, StorageUnavailableError)  # same class S3 InvalidRange maps to

    @pytest.mark.parametrize(
        "kwargs", [{"chunk_size": 0}, {"offset": -1}, {"length": -1}], ids=["chunk0", "neg-offset", "neg-length"]
    )
    def test_invalid_arguments(self, stored, kwargs) -> None:
        with pytest.raises(StorageConfigurationError):
            stored.iter_object_chunks("r", **kwargs)

    def test_missing_object_raises_not_found_before_streaming(self, backend: FilesystemBackend) -> None:
        with pytest.raises(StorageObjectNotFoundError):
            backend.iter_object_chunks("nope/missing")
        with pytest.raises(StorageObjectNotFoundError):
            backend.iter_object_chunks("missing")

    def test_open_reader_survives_replace_and_delete(self, stored) -> None:
        chunks = stored.iter_object_chunks("r", chunk_size=10)
        first = next(chunks)
        _put(stored, "r", b"replacement")
        rest = b"".join(chunks)
        assert first + rest == self.PAYLOAD
        chunks = stored.iter_object_chunks("r", chunk_size=2)
        stored.remove_object("r")
        assert b"".join(chunks) == b"replacement"

    def test_parse_bytes_range_against_backend(self, stored) -> None:
        """The API's Range parser and the backend agree on inclusive end offsets."""
        from app.core.content_service import parse_bytes_range

        for header, want in [
            ("bytes=0-0", self.PAYLOAD[:1]),
            ("bytes=-10", self.PAYLOAD[-10:]),
            ("bytes=1000-", self.PAYLOAD[1000:]),
            ("bytes=10-5000", self.PAYLOAD[10:]),
        ]:
            start, end = parse_bytes_range(header, len(self.PAYLOAD))
            got = _get(stored, "r", offset=start, length=end - start + 1)
            assert got == want, header
        with pytest.raises(ValueError, match="unsatisfiable"):
            parse_bytes_range("bytes=1024-", len(self.PAYLOAD))


# ---------------------------------------------------------------------------
# stat / ETag / delete
# ---------------------------------------------------------------------------


class TestStatEtagDelete:
    def test_etag_is_md5_computed_during_the_write(self, backend: FilesystemBackend, monkeypatch) -> None:
        payload = b"etag me"
        _put(backend, "e", payload)
        # Prove stat does not re-read the content to compute the digest.
        monkeypatch.setattr(fs_mod.FilesystemBackend, "iter_object_chunks", None)
        assert backend.stat_object("e") == (len(payload), hashlib.md5(payload).hexdigest())

    def test_object_without_metadata_gets_a_weak_etag(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "e", b"bytes")
        (root / "objects" / ".meta-e").unlink()
        size, etag = backend.stat_object("e")
        st = (root / "objects" / "=e").stat()
        assert size == 5
        assert etag == f'W/"{st.st_size:x}-{st.st_mtime_ns:x}"'

    def test_hand_copied_object_gets_a_weak_etag(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "e", b"bytes")
        replacement = root / "objects" / "hand"
        replacement.write_bytes(b"BYTES")
        os.replace(replacement, root / "objects" / "=e")
        size, etag = backend.stat_object("e")
        assert size == 5 and etag.startswith('W/"')

    def test_corrupt_metadata_falls_back_to_weak_etag(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "e", b"bytes")
        (root / "objects" / ".meta-e").write_text("[not a dict]")
        assert backend.stat_object("e")[1].startswith('W/"')
        (root / "objects" / ".meta-e").write_text("{broken")
        assert backend.stat_object("e")[1].startswith('W/"')

    def test_stat_missing(self, backend: FilesystemBackend) -> None:
        with pytest.raises(StorageObjectNotFoundError) as exc:
            backend.stat_object("a/b/c")
        assert isinstance(exc.value, FileNotFoundError)

    def test_delete_is_idempotent_and_removes_metadata(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "d/x", b"v")
        assert backend.remove_object("d/x") is None
        assert backend.remove_object("d/x") is None
        assert backend.remove_object("never/existed/at/all") is None
        assert not (root / "objects" / "d" / ".meta-d").exists()
        assert _internal_files(root, ".meta-") == []
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("d/x")

    def test_delete_with_metadata_only(self, backend: FilesystemBackend, root: Path) -> None:
        _put(backend, "m", b"v")
        (root / "objects" / "=m").unlink()
        backend.remove_object("m")
        assert not (root / "objects" / ".meta-m").exists()


# ---------------------------------------------------------------------------
# Error mapping, free space, KMS
# ---------------------------------------------------------------------------


def _enospc_write(fd, data):
    raise OSError(errno.ENOSPC, "No space left on device")


class TestErrorMapping:
    def test_enospc_during_write_maps_to_insufficient_space(self, backend: FilesystemBackend, root: Path, monkeypatch) -> None:
        monkeypatch.setattr(fs_mod, "_os_write", _enospc_write)
        with pytest.raises(StorageInsufficientSpaceError) as exc:
            backend.put_object_streaming("models/full.bin", io.BytesIO(b"x" * 1000))
        assert isinstance(exc.value, StorageUnavailableError)
        assert str(root) not in str(exc.value)
        monkeypatch.undo()
        assert _internal_files(root, ".tmp-") == []
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("models/full.bin")

    @pytest.mark.parametrize(
        ("code", "expected"),
        [
            (getattr(errno, "EDQUOT", errno.ENOSPC), StorageInsufficientSpaceError),
            (errno.EROFS, StorageUnavailableError),
            (errno.EIO, StorageUnavailableError),
            (errno.EACCES, StorageUnavailableError),
            (errno.EPERM, StorageUnavailableError),
            (errno.ENAMETOOLONG, StorageInvalidKeyError),
            (errno.ELOOP, StorageConfigurationError),
            (errno.EISDIR, StorageConfigurationError),
        ],
    )
    def test_os_errors_map_to_the_taxonomy_without_paths(self, backend: FilesystemBackend, root: Path, monkeypatch, code, expected) -> None:
        def failing(fd, data):
            raise OSError(code, os.strerror(code), str(root / "objects" / "secret-path"))

        monkeypatch.setattr(fs_mod, "_os_write", failing)
        with pytest.raises(expected) as exc:
            _put(backend, "k", b"v")
        assert str(root) not in str(exc.value)
        assert "secret-path" not in str(exc.value)

    def test_unknown_errno_is_unavailable(self) -> None:
        err = fs_mod._map_os_error(
            OSError(errno.EBUSY, "busy"), op="write", object_key="k", location="/x", missing_is_not_found=False
        )
        assert type(err) is StorageUnavailableError

    def test_missing_during_write_is_not_reported_as_not_found(self) -> None:
        err = fs_mod._map_os_error(
            OSError(errno.ENOENT, "gone"), op="write", object_key="k", location="/x", missing_is_not_found=False
        )
        assert not isinstance(err, StorageObjectNotFoundError)

    def test_known_size_write_refused_when_it_would_breach_the_reserve(self, root: Path, monkeypatch) -> None:
        backend = _make_backend(root, min_free_bytes=1000)
        monkeypatch.setattr(fs_mod, "_statvfs", lambda _p: SimpleNamespace(f_bavail=15, f_frsize=100))
        _put(backend, "fits", b"x" * 500)
        with pytest.raises(StorageInsufficientSpaceError, match="FILESYSTEM_MIN_FREE_BYTES"):
            _put(backend, "too-big", b"x" * 501)
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("too-big")
        assert _internal_files(root, ".tmp-") == []

    def test_streaming_refused_up_front_when_already_below_reserve(self, root: Path, monkeypatch) -> None:
        backend = _make_backend(root, min_free_bytes=1000)
        monkeypatch.setattr(fs_mod, "_statvfs", lambda _p: SimpleNamespace(f_bavail=9, f_frsize=100))
        with pytest.raises(StorageInsufficientSpaceError):
            backend.put_object_streaming("s", io.BytesIO(b"x"))

    def test_streaming_stops_cleanly_when_the_reserve_is_reached(self, root: Path, monkeypatch) -> None:
        backend = _make_backend(root, min_free_bytes=1000)
        free = iter([10_000, 10_000, 500])
        monkeypatch.setattr(fs_mod, "_statvfs", lambda _p: SimpleNamespace(f_bavail=next(free), f_frsize=1))
        with pytest.raises(StorageInsufficientSpaceError):
            backend.put_object_streaming("s", io.BytesIO(b"y" * 100), part_size=10)
        assert _internal_files(root, ".tmp-") == []
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("s")

    def test_statvfs_failure_maps_to_unavailable(self, backend: FilesystemBackend, monkeypatch) -> None:
        def broken(_p):
            raise OSError(errno.EIO, "io")

        monkeypatch.setattr(fs_mod, "_statvfs", broken)
        with pytest.raises(StorageUnavailableError):
            backend.free_bytes()

    def test_customer_managed_key_is_refused_loudly(self, backend: FilesystemBackend) -> None:
        for call in (
            lambda: backend.put_object("k", io.BytesIO(b"v"), 1, kms_key_reference="arn:aws:kms:x"),
            lambda: backend.put_object_streaming("k", io.BytesIO(b"v"), kms_key_reference="arn:aws:kms:x"),
        ):
            with pytest.raises(StorageConfigurationError, match="customer-managed key"):
                call()
        with pytest.raises(StorageObjectNotFoundError):
            backend.stat_object("k")
        backend.put_object("k", io.BytesIO(b"v"), 1, kms_key_reference="  ")

    def test_negative_size_is_refused(self, backend: FilesystemBackend) -> None:
        with pytest.raises(StorageConfigurationError):
            backend.put_object("k", io.BytesIO(b""), -1)


# ---------------------------------------------------------------------------
# Presigned URLs
# ---------------------------------------------------------------------------


def _query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


class TestPresignedUrls:
    def test_url_shape_and_binding(self, backend: FilesystemBackend, monkeypatch) -> None:
        monkeypatch.setattr(settings, "api_public_url", "https://hub.example.com/")
        monkeypatch.setattr(fs_mod, "_now", lambda: 1_000_000.0)
        url = backend.get_presigned_download_url("models/a b/ü.bin", expires_seconds=60)
        parsed = urlparse(url)
        assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == (
            "https://hub.example.com/api/v1/storage/filesystem/object"
        )
        q = _query(url)
        assert q["key"] == "models/a b/ü.bin"
        assert q["expires"] == "1000060"
        verify_presigned_request("GET", q["key"], int(q["expires"]), q["signature"])
        with pytest.raises(PresignedUrlError) as exc:
            verify_presigned_request("PUT", q["key"], int(q["expires"]), q["signature"])
        assert exc.value.reason == "invalid"
        with pytest.raises(PresignedUrlError):
            verify_presigned_request("GET", "models/a b/other.bin", int(q["expires"]), q["signature"])
        with pytest.raises(PresignedUrlError):
            verify_presigned_request("GET", q["key"], int(q["expires"]) + 3600, q["signature"])
        with pytest.raises(PresignedUrlError):
            verify_presigned_request("GET", q["key"], int(q["expires"]), "0" * 64)
        with pytest.raises(PresignedUrlError):
            verify_presigned_request("GET", q["key"], int(q["expires"]), "not-hex-é")

    def test_upload_url_binds_put(self, backend: FilesystemBackend) -> None:
        q = _query(backend.get_presigned_upload_url("u", expires_seconds=60))
        verify_presigned_request("PUT", "u", int(q["expires"]), q["signature"])
        with pytest.raises(PresignedUrlError):
            verify_presigned_request("GET", "u", int(q["expires"]), q["signature"])

    def test_expiry_has_no_grace(self, backend: FilesystemBackend, monkeypatch) -> None:
        monkeypatch.setattr(fs_mod, "_now", lambda: 5_000.0)
        q = _query(backend.get_presigned_download_url("k", expires_seconds=10))
        verify_presigned_request("GET", "k", 5_010, q["signature"], now=5_010.0)
        with pytest.raises(PresignedUrlError) as exc:
            verify_presigned_request("GET", "k", 5_010, q["signature"], now=5_010.001)
        assert exc.value.reason == "expired"

    def test_default_ttls_come_from_settings(self, backend: FilesystemBackend, monkeypatch) -> None:
        monkeypatch.setattr(fs_mod, "_now", lambda: 0.0)
        monkeypatch.setattr(settings, "content_presign_download_ttl_seconds", 123)
        monkeypatch.setattr(settings, "content_presign_upload_ttl_seconds", 456)
        assert _query(backend.get_presigned_download_url("k"))["expires"] == "123"
        assert _query(backend.get_presigned_upload_url("k"))["expires"] == "456"

    @pytest.mark.parametrize("ttl", [0, -5, 7 * 24 * 3600 + 1])
    def test_ttl_bounds(self, backend: FilesystemBackend, ttl: int) -> None:
        with pytest.raises(StorageConfigurationError):
            backend.get_presigned_download_url("k", expires_seconds=ttl)

    def test_rotating_secret_key_invalidates_urls(self, backend: FilesystemBackend, monkeypatch) -> None:
        q = _query(backend.get_presigned_download_url("k", expires_seconds=60))
        monkeypatch.setattr(settings, "secret_key", "a-different-secret")
        with pytest.raises(PresignedUrlError):
            verify_presigned_request("GET", "k", int(q["expires"]), q["signature"])

    def test_signature_is_not_the_raw_secret_hmac(self, monkeypatch) -> None:
        import hmac as _hmac

        monkeypatch.setattr(settings, "secret_key", "s3cret")
        raw = _hmac.new(b"s3cret", b"GET\n1\nk", hashlib.sha256).hexdigest()
        assert presign_signature("GET", "k", 1) != raw

    def test_empty_secret_is_a_configuration_error(self, monkeypatch) -> None:
        monkeypatch.setattr(settings, "secret_key", "")
        with pytest.raises(StorageConfigurationError, match="SECRET_KEY"):
            presign_signature("GET", "k", 1)


# ---------------------------------------------------------------------------
# Registry, placement, module delegates, content service
# ---------------------------------------------------------------------------


@pytest.fixture
def configured(root: Path, monkeypatch) -> Path:
    """Point the process settings at a filesystem store, as DEFAULT_STORAGE_BACKEND=filesystem would."""
    _configure_filesystem(monkeypatch, root)
    FilesystemBackend().ensure_bucket()
    return root


class TestRegistryAndPlacement:
    def test_filesystem_is_registered_and_built_from_settings(self, configured: Path) -> None:
        from app.core.storage import registered_storage_backend_names
        from app.core.storage.registry import get_storage_backend

        assert "filesystem" in registered_storage_backend_names()
        backend = get_storage_backend("filesystem")
        assert isinstance(backend, FilesystemBackend)
        assert isinstance(backend, StorageBackend)
        assert backend.root == os.path.realpath(configured)

    def test_unconfigured_filesystem_backend_fails_clearly(self, monkeypatch) -> None:
        from app.core.storage.registry import get_storage_backend

        monkeypatch.setattr(settings, "filesystem_root", None)
        with pytest.raises(StorageConfigurationError, match="FILESYSTEM_ROOT"):
            get_storage_backend("filesystem")

    def test_default_backend_switch_routes_module_delegates(self, configured: Path) -> None:
        import app.core.storage as storage

        storage.ensure_bucket()
        storage.put_object("legacy/key.bin", io.BytesIO(b"legacy"), 6)
        assert storage.stat_object("legacy/key.bin")[0] == 6
        assert b"".join(storage.iter_object_chunks("legacy/key.bin")) == b"legacy"
        assert storage.put_object_streaming("legacy/s", io.BytesIO(b"abc"))[0] == 3
        assert "/storage/filesystem/object?" in storage.get_presigned_download_url("legacy/key.bin")
        assert "/storage/filesystem/object?" in storage.get_presigned_upload_url("legacy/key.bin")
        storage.remove_object("legacy/key.bin")
        assert (configured / "objects" / "legacy" / "=s").read_bytes() == b"abc"

    def test_placement_resolves_null_columns_to_filesystem(self, configured: Path) -> None:
        from app.core.storage.placement import placement_requires_orchestration, resolve_storage_placement

        version = SimpleNamespace(storage_backend=None, storage_bucket=None, storage_region=None)
        placement = resolve_storage_placement(version)
        assert placement.backend_name == "filesystem"
        assert isinstance(placement.backend, FilesystemBackend)
        assert placement.bucket is None and placement.region is None
        assert not placement_requires_orchestration({"storage_backend": "filesystem"})

    def test_placement_refuses_bucket_or_region_on_filesystem(self, configured: Path) -> None:
        from app.core.storage.placement import resolve_storage_placement

        for extra in ({"storage_bucket": "b"}, {"storage_region": "r"}):
            version = SimpleNamespace(storage_backend="filesystem", storage_bucket=None, storage_region=None)
            for k, v in extra.items():
                setattr(version, k, v)
            with pytest.raises(StorageConfigurationError, match="does not support bucket or region"):
                resolve_storage_placement(version)

    async def test_content_service_upload_download_verify_detach(self, configured: Path) -> None:
        from app.core import content_service

        version = SimpleNamespace(
            id="v1",
            content_kind="none",
            storage_path=None,
            external_uri=None,
            artifact_id=None,
            inline_content=None,
            endpoint_url=None,
            checksum_sha256=None,
            checksum_verified_at=None,
            file_size=None,
            content_type=None,
            media_type=None,
            storage_backend=None,
            storage_bucket=None,
            storage_region=None,
        )
        payload = os.urandom(70_000)
        result = await content_service.attach_uploaded(
            None,
            version,
            io.BytesIO(payload),
            org_id=None,
            asset_type="model",
            asset_id="m1",
            filename="weights.bin",
        )
        assert result.checksum_sha256 == hashlib.sha256(payload).hexdigest()
        assert version.storage_path == "models/m1/versions/v1/weights.bin"
        streamed = content_service.open_uploaded_content_stream(version, range_header="bytes=100-199")
        assert streamed.partial and streamed.content_length == 100
        assert b"".join(streamed.chunks) == payload[100:200]
        whole = content_service.open_uploaded_content_stream(version)
        assert b"".join(whole.chunks) == payload
        verdict = await content_service._verify_uploaded(version)
        assert verdict.ok and verdict.checksum_match
        assert verdict.etag == hashlib.md5(payload).hexdigest()
        url = await content_service.presign_download(version)
        assert "signature=" in url
        await content_service.detach(version, delete_object=True)
        assert _internal_files(configured, "=") == []

    async def test_content_service_refuses_dot_dot_filename_with_invalid_key(self, configured: Path) -> None:
        from app.core import content_service

        version = SimpleNamespace(
            id="v1", content_kind="none", storage_path=None, file_size=None,
            storage_backend=None, storage_bucket=None, storage_region=None,
        )
        with pytest.raises(StorageInvalidKeyError):
            await content_service.attach_uploaded(
                None, version, io.BytesIO(b"x"), org_id=None, asset_type="model", asset_id="m1", filename=".."
            )

    def test_every_storage_error_is_a_storage_error(self) -> None:
        for cls in (StorageInvalidKeyError, StorageInvalidRangeError, StorageInsufficientSpaceError, PresignedUrlError):
            assert issubclass(cls, StorageError)
        assert not issubclass(StorageInvalidKeyError, ValueError)
