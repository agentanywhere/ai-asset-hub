"""Local-filesystem storage backend (opt-in, single node).

Selected with ``DEFAULT_STORAGE_BACKEND=filesystem`` and ``FILESYSTEM_ROOT``.
Content lives in a directory on a volume, so a small install needs no object
store. The design note is ``docs/explanation/filesystem-backend.md``; the
summary below is what a reviewer needs to check the code against it.

On-disk layout (store format 1)::

    <FILESYSTEM_ROOT>/
        aihub-store.json                 marker: {"format": 1, ...}
        objects/                         0700
            <dir>/<dir>/.../=<leaf>      object bytes, 0600
            <dir>/.../.meta-<leaf>       JSON: key, size, md5, sha256, inode, mtime
            <dir>/.../.tmp-<32 hex>      in-flight write (removed or renamed)

Key mapping. A key is split on ``/``. Each segment is UTF-8 encoded and every
byte outside ``[a-z0-9._-]`` (and a leading ``.``) becomes ``%XX`` with
upper-case hex. Upper-case letters are escaped too, so two keys never map to
names that differ only in case (case-insensitive volumes stay collision free).
Directory segments are stored as their encoding; the last segment is stored
as ``=`` + encoding, so a key ``a`` and a key ``a/b`` never fight over one
name. An encoding longer than 200 bytes is replaced by ``~`` + SHA-256 of the
raw segment. ``=``, ``~`` and ``.`` never begin an encoded segment, so data
files, hashed names and the Hub's own ``.tmp-`` / ``.meta-`` files occupy
disjoint name spaces.

Path safety. Every component below the root is opened relative to its parent
directory descriptor with ``O_NOFOLLOW``; a symbolic link anywhere inside the
store is refused rather than followed. The root itself is resolved once with
``realpath`` (an operator may point it through a link).

Writes. Bytes go to ``.tmp-<random>`` (``O_CREAT|O_EXCL``, mode 0600) in the
destination directory, are fsynced, renamed over the final name, and the
directory is fsynced. A failed or aborted write removes its temporary file;
temporary files left by a crash are removed at startup once older than
``FILESYSTEM_TEMP_MAX_AGE_SECONDS``.
"""

from __future__ import annotations

import errno
import hashlib
import hmac
import json
import logging
import os
import secrets
import stat
import threading
import time
from typing import BinaryIO, Callable, Iterator
from urllib.parse import quote, urlencode

from app.core.config import settings
from app.core.storage.base import (
    StorageConfigurationError,
    StorageError,
    StorageInsufficientSpaceError,
    StorageInvalidKeyError,
    StorageInvalidRangeError,
    StorageObjectNotFoundError,
    StorageUnavailableError,
)

log = logging.getLogger(__name__)

__all__ = [
    "FilesystemBackend",
    "PresignedUrlError",
    "STORE_FORMAT",
    "MAX_KEY_BYTES",
    "MAX_PRESIGN_TTL_SECONDS",
    "PRESIGNED_OBJECT_PATH",
    "encode_segment",
    "decode_segment",
    "object_relative_path",
    "key_from_relative_path",
    "validate_object_key",
    "presign_signature",
    "verify_presigned_request",
]

STORE_FORMAT = 1
MARKER_NAME = "aihub-store.json"
OBJECTS_DIR = "objects"
DATA_PREFIX = "="
META_PREFIX = ".meta-"
TEMP_PREFIX = ".tmp-"
PROBE_PREFIX = ".probe-"
HASHED_PREFIX = "~"
MAX_KEY_BYTES = 1024
MAX_ENCODED_SEGMENT = 200
# Same ceiling as S3 SigV4 presigned URLs.
MAX_PRESIGN_TTL_SECONDS = 7 * 24 * 60 * 60
# Entries a freshly formatted volume may already hold when the store adopts it.
_ADOPTABLE_ENTRIES = frozenset({"lost+found"})
_SAFE_BYTES = frozenset(b"abcdefghijklmnopqrstuvwxyz0123456789._-")
_READ_CHUNK = 1024 * 1024
# Route served by app.api.storage_filesystem_api, under API_V1_PREFIX.
PRESIGNED_OBJECT_PATH = "/storage/filesystem/object"
_PRESIGN_CONTEXT = b"aihub/filesystem-presigned-url/v1"

_DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
_READ_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
_CREATE_FLAGS = (
    os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
)

# Indirections so tests can simulate a full disk or I/O errors without touching
# the process-wide ``os`` module.
_os_write: Callable[[int, bytes | memoryview], int] = os.write
_os_fsync: Callable[[int], None] = os.fsync
_statvfs = os.statvfs
_now: Callable[[], float] = time.time

_INITIALISED_ROOTS: set[str] = set()
_INIT_LOCK = threading.Lock()


class PresignedUrlError(StorageError):
    """A filesystem presigned URL was malformed, forged, for another method, or expired."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


# ---------------------------------------------------------------------------
# Key mapping
# ---------------------------------------------------------------------------


def validate_object_key(object_key: object) -> list[str]:
    """Return the ``/``-separated segments of ``object_key`` or raise.

    Raises:
        StorageInvalidKeyError: empty, not a string, absolute, NUL, backslash,
            an empty / ``.`` / ``..`` segment, not valid UTF-8, or longer than
            :data:`MAX_KEY_BYTES` bytes.
    """
    if not isinstance(object_key, str) or not object_key:
        raise StorageInvalidKeyError("object key must be a non-empty string")
    if "\x00" in object_key:
        raise StorageInvalidKeyError("object key must not contain NUL")
    if "\\" in object_key:
        raise StorageInvalidKeyError("object key must not contain a backslash")
    if object_key.startswith("/"):
        raise StorageInvalidKeyError("object key must be relative, not absolute")
    try:
        raw = object_key.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise StorageInvalidKeyError("object key must be valid UTF-8") from exc
    if len(raw) > MAX_KEY_BYTES:
        raise StorageInvalidKeyError(f"object key is longer than {MAX_KEY_BYTES} bytes")
    segments = object_key.split("/")
    for segment in segments:
        if segment == "":
            raise StorageInvalidKeyError("object key must not contain an empty segment ('//' or a trailing '/')")
        if segment in {".", ".."}:
            raise StorageInvalidKeyError("object key must not contain '.' or '..' segments")
    return segments


def encode_segment(segment: str) -> str:
    """Encode one key segment as a file-name-safe, case-insensitive-safe string."""
    raw = segment.encode("utf-8")
    out: list[str] = []
    for index, byte in enumerate(raw):
        if byte in _SAFE_BYTES and not (index == 0 and byte == 0x2E):
            out.append(chr(byte))
        else:
            out.append(f"%{byte:02X}")
    encoded = "".join(out)
    if len(encoded) > MAX_ENCODED_SEGMENT:
        return HASHED_PREFIX + hashlib.sha256(raw).hexdigest()
    return encoded


def decode_segment(encoded: str) -> str | None:
    """Invert :func:`encode_segment`. ``None`` for a hashed (one-way) name."""
    if encoded.startswith(HASHED_PREFIX):
        return None
    raw = bytearray()
    index = 0
    while index < len(encoded):
        char = encoded[index]
        if char == "%":
            raw.append(int(encoded[index + 1 : index + 3], 16))
            index += 3
        else:
            raw.append(ord(char))
            index += 1
    return raw.decode("utf-8")


def _encoded_parts(object_key: str) -> tuple[list[str], str]:
    segments = validate_object_key(object_key)
    dirs = [encode_segment(s) for s in segments[:-1]]
    leaf = encode_segment(segments[-1])
    return dirs, leaf


def object_relative_path(object_key: str) -> str:
    """Path of the object's data file relative to ``FILESYSTEM_ROOT``."""
    dirs, leaf = _encoded_parts(object_key)
    return "/".join([OBJECTS_DIR, *dirs, DATA_PREFIX + leaf])


def key_from_relative_path(relative: str) -> str | None:
    """Recover a key from a data-file path relative to the root.

    Returns ``None`` when the path is not a data file or a segment was hashed
    (the key is then recorded in the object's ``.meta-`` file).
    """
    parts = relative.split("/")
    if len(parts) < 2 or parts[0] != OBJECTS_DIR or not parts[-1].startswith(DATA_PREFIX):
        return None
    decoded: list[str] = []
    for name in [*parts[1:-1], parts[-1][len(DATA_PREFIX) :]]:
        segment = decode_segment(name)
        if segment is None:
            return None
        decoded.append(segment)
    return "/".join(decoded)


# ---------------------------------------------------------------------------
# Presigned URLs (HMAC, served by the API)
# ---------------------------------------------------------------------------


def _presign_key() -> bytes:
    secret = (settings.secret_key or "").encode("utf-8")
    if not secret:
        raise StorageConfigurationError("SECRET_KEY is required to sign filesystem presigned URLs")
    # Domain separation: the URL key is never the raw SECRET_KEY used for JWTs.
    return hmac.new(secret, _PRESIGN_CONTEXT, hashlib.sha256).digest()


def presign_signature(method: str, object_key: str, expires_at: int) -> str:
    """HMAC-SHA256 over method, expiry and key (the key last, so fields cannot shift)."""
    message = f"{method.upper()}\n{int(expires_at)}\n{object_key}".encode("utf-8")
    return hmac.new(_presign_key(), message, hashlib.sha256).hexdigest()


def verify_presigned_request(
    method: str,
    object_key: str,
    expires_at: int,
    signature: str,
    *,
    now: float | None = None,
) -> None:
    """Raise :class:`PresignedUrlError` unless the URL authorises ``method`` on ``object_key`` now.

    The signature is compared in constant time before the expiry is looked at.
    There is no clock-skew allowance: the same Hub deployment signs and checks
    the URL, and the filesystem backend is single node, so one clock is in play.
    """
    validate_object_key(object_key)
    supplied = (signature or "").strip().lower()
    expected = presign_signature(method, object_key, expires_at)
    if not hmac.compare_digest(supplied.encode("ascii", "replace"), expected.encode("ascii")):
        raise PresignedUrlError("invalid", "presigned URL signature does not match this request")
    current = _now() if now is None else now
    if current > int(expires_at):
        raise PresignedUrlError("expired", "presigned URL has expired")


def _presigned_url(method: str, object_key: str, ttl: int) -> str:
    if ttl <= 0 or ttl > MAX_PRESIGN_TTL_SECONDS:
        raise StorageConfigurationError(
            f"presigned URL lifetime must be between 1 and {MAX_PRESIGN_TTL_SECONDS} seconds"
        )
    validate_object_key(object_key)
    expires_at = int(_now()) + int(ttl)
    query = urlencode(
        {
            "key": object_key,
            "expires": expires_at,
            "signature": presign_signature(method, object_key, expires_at),
        },
        quote_via=quote,
    )
    base = (settings.api_public_url or "").rstrip("/")
    return f"{base}{settings.api_v1_prefix}{PRESIGNED_OBJECT_PATH}?{query}"


# ---------------------------------------------------------------------------
# Error mapping
# ---------------------------------------------------------------------------

_FULL_ERRNOS = frozenset(e for e in (errno.ENOSPC, getattr(errno, "EDQUOT", None)) if e is not None)


def _map_os_error(
    exc: OSError,
    *,
    op: str,
    object_key: str | None,
    location: str,
    missing_is_not_found: bool,
) -> StorageError:
    """Translate ``exc`` into the storage taxonomy. Paths go to the log only."""
    code = exc.errno
    name = errno.errorcode.get(code or 0, "unknown")
    target = f" for {object_key!r}" if object_key else ""
    log.warning("filesystem storage %s failed%s at %s: %s", op, target, location, exc)
    if code == errno.ENOENT and missing_is_not_found:
        return StorageObjectNotFoundError(object_key or "object")
    if code in _FULL_ERRNOS:
        return StorageInsufficientSpaceError(f"filesystem storage is full ({name}){target}")
    if code == errno.ELOOP:
        return StorageConfigurationError(f"refused a symbolic link inside the filesystem store{target}")
    if code in {errno.ENOTDIR, errno.EISDIR}:
        return StorageConfigurationError(f"unexpected entry type inside the filesystem store{target}")
    if code == errno.ENAMETOOLONG:
        return StorageInvalidKeyError(f"object key maps to a name the volume cannot hold{target}")
    if code in {errno.EACCES, errno.EPERM}:
        return StorageUnavailableError(f"filesystem storage permission denied ({name}) during {op}{target}")
    return StorageUnavailableError(f"filesystem storage {op} failed ({name}){target}")


def _explain_link(exc: OSError, name: str, dir_fd: int) -> OSError:
    """Report a symlinked component as ELOOP on every platform.

    Linux answers ``O_NOFOLLOW|O_DIRECTORY`` on a symlink with ELOOP, macOS with
    ENOTDIR; ``lstat`` tells the two cases apart.
    """
    if exc.errno == errno.ENOTDIR:
        try:
            if stat.S_ISLNK(os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode):
                return OSError(errno.ELOOP, "symbolic link in path", name)
        except OSError:
            pass
    return exc


def _write_all(fd: int, chunk: bytes | bytearray | memoryview) -> None:
    view = memoryview(chunk)
    while view:
        written = _os_write(fd, view)
        if written <= 0:
            raise OSError(errno.EIO, "short write")
        view = view[written:]


def _close_quietly(fd: int) -> None:
    try:
        os.close(fd)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------


class FilesystemBackend:
    """:class:`~app.core.storage.base.StorageBackend` over a local directory."""

    def __init__(
        self,
        *,
        root: str | None = None,
        min_free_bytes: int | None = None,
        temp_max_age_seconds: int | None = None,
    ) -> None:
        raw = root if root is not None else settings.filesystem_root
        raw = (raw or "").strip()
        if not raw:
            raise StorageConfigurationError(
                "the filesystem storage backend needs FILESYSTEM_ROOT (an absolute directory path)"
            )
        if not os.path.isabs(raw):
            raise StorageConfigurationError("FILESYSTEM_ROOT must be an absolute path")
        if not (hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY") and os.open in os.supports_dir_fd):
            raise StorageConfigurationError(
                "the filesystem storage backend needs a POSIX platform (O_NOFOLLOW and dir_fd support)"
            )
        resolved = os.path.realpath(raw)
        if resolved == os.path.sep:
            raise StorageConfigurationError("FILESYSTEM_ROOT must not be the filesystem root '/'")
        self._root = resolved
        self._objects = os.path.join(resolved, OBJECTS_DIR)
        self._min_free = int(
            settings.filesystem_min_free_bytes if min_free_bytes is None else min_free_bytes
        )
        self._temp_max_age = int(
            settings.filesystem_temp_max_age_seconds if temp_max_age_seconds is None else temp_max_age_seconds
        )
        if self._min_free < 0:
            raise StorageConfigurationError("FILESYSTEM_MIN_FREE_BYTES must be zero or more")

    # -- properties -------------------------------------------------------

    @property
    def root(self) -> str:
        return self._root

    @property
    def min_free_bytes(self) -> int:
        return self._min_free

    # -- directory handling ----------------------------------------------

    def _open_root(self) -> int:
        try:
            return os.open(self._root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0))
        except OSError as exc:
            raise StorageUnavailableError(
                "filesystem store root is missing or unreadable; check FILESYSTEM_ROOT and the volume"
            ) from _log_root_error(exc, self._root)

    def _open_objects(self) -> int:
        root_fd = self._open_root()
        try:
            return os.open(OBJECTS_DIR, _DIR_FLAGS, dir_fd=root_fd)
        except FileNotFoundError as exc:
            raise StorageUnavailableError(
                "filesystem store is not initialised (the API creates it at startup)"
            ) from _log_root_error(exc, self._objects)
        except OSError as exc:
            raise _map_os_error(
                _explain_link(exc, OBJECTS_DIR, root_fd),
                op="open",
                object_key=None,
                location=self._objects,
                missing_is_not_found=False,
            ) from exc
        finally:
            os.close(root_fd)

    def _open_parent(self, dirs: list[str], *, create: bool, object_key: str) -> int:
        """Open the directory that holds ``object_key``'s files, never following links."""
        fd = self._open_objects()
        location = self._objects
        try:
            for name in dirs:
                location = os.path.join(location, name)
                if create:
                    try:
                        os.mkdir(name, 0o700, dir_fd=fd)
                    except FileExistsError:
                        pass
                try:
                    next_fd = os.open(name, _DIR_FLAGS, dir_fd=fd)
                except OSError as exc:
                    raise _explain_link(exc, name, fd) from exc
                os.close(fd)
                fd = next_fd
            return fd
        except OSError as exc:
            _close_quietly(fd)
            raise _map_os_error(
                exc,
                op="write" if create else "lookup",
                object_key=object_key,
                location=location,
                missing_is_not_found=not create,
            ) from exc

    def _location(self, dirs: list[str], name: str) -> str:
        path = os.path.normpath(os.path.join(self._objects, *dirs, name))
        # Structural guarantee from validate_object_key + encode_segment; checked anyway.
        if os.path.commonpath([path, self._objects]) != self._objects or path == self._objects:
            raise StorageInvalidKeyError("object key resolves outside the filesystem store")
        return path

    # -- free space -------------------------------------------------------

    def free_bytes(self) -> int:
        try:
            st = _statvfs(self._root)
        except OSError as exc:
            raise _map_os_error(
                exc, op="statvfs", object_key=None, location=self._root, missing_is_not_found=False
            ) from exc
        return int(st.f_bavail) * int(st.f_frsize)

    def check_free_space(self, incoming_bytes: int) -> None:
        """Refuse a write that would leave less than ``FILESYSTEM_MIN_FREE_BYTES`` free."""
        free = self.free_bytes()
        if free - max(0, int(incoming_bytes)) < self._min_free:
            raise StorageInsufficientSpaceError(
                f"refusing a {int(incoming_bytes)}-byte write: the volume would drop below "
                "FILESYSTEM_MIN_FREE_BYTES free"
            )

    # -- atomic write core -----------------------------------------------

    def _atomic_write(
        self,
        dir_fd: int,
        final_name: str,
        chunks: Iterator[bytes],
        *,
        object_key: str | None,
        location: str,
        on_written: Callable[[int], None] | None = None,
    ) -> os.stat_result:
        """Write ``chunks`` to a temp file in ``dir_fd``, fsync, rename onto ``final_name``.

        Does not fsync the directory; the caller does once all renames are done.
        Returns the ``fstat`` of the file as written (inode and mtime survive the rename).
        """
        temp_name = TEMP_PREFIX + secrets.token_hex(16)
        fd = -1
        renamed = False
        try:
            fd = os.open(temp_name, _CREATE_FLAGS, 0o600, dir_fd=dir_fd)
            for chunk in chunks:
                if chunk:
                    _write_all(fd, chunk)
                    if on_written is not None:
                        on_written(len(chunk))
            _os_fsync(fd)
            written = os.fstat(fd)
            os.close(fd)
            fd = -1
            os.rename(temp_name, final_name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            renamed = True
            return written
        except OSError as exc:
            raise _map_os_error(
                exc, op="write", object_key=object_key, location=location, missing_is_not_found=False
            ) from exc
        finally:
            if fd >= 0:
                _close_quietly(fd)
            if not renamed:
                try:
                    os.unlink(temp_name, dir_fd=dir_fd)
                except FileNotFoundError:
                    pass
                except OSError as cleanup_exc:  # pragma: no cover - logged, original error wins
                    log.warning("could not remove temporary file %s: %s", temp_name, cleanup_exc)

    def _fsync_dir(self, dir_fd: int, *, object_key: str | None, location: str) -> None:
        try:
            _os_fsync(dir_fd)
        except OSError as exc:
            raise _map_os_error(
                exc, op="fsync", object_key=object_key, location=location, missing_is_not_found=False
            ) from exc

    def _store(
        self,
        object_key: str,
        source: Iterator[bytes],
        *,
        content_type: str,
        streaming_check_every: int | None,
    ) -> tuple[int, str, str]:
        dirs, leaf = _encoded_parts(object_key)
        data_name = DATA_PREFIX + leaf
        location = self._location(dirs, data_name)
        md5 = hashlib.md5(usedforsecurity=False)
        sha256 = hashlib.sha256()
        total = 0
        since_check = 0

        def hashed() -> Iterator[bytes]:
            nonlocal total
            for chunk in source:
                if not isinstance(chunk, (bytes, bytearray, memoryview)):
                    raise TypeError("storage stream must yield bytes")
                md5.update(chunk)
                sha256.update(chunk)
                total += len(chunk)
                yield bytes(chunk)

        def periodic_check(n: int) -> None:
            nonlocal since_check
            if streaming_check_every is None:
                return
            since_check += n
            if since_check >= streaming_check_every:
                since_check = 0
                self.check_free_space(0)

        dir_fd = self._open_parent(dirs, create=True, object_key=object_key)
        try:
            written = self._atomic_write(
                dir_fd,
                data_name,
                hashed(),
                object_key=object_key,
                location=location,
                on_written=periodic_check,
            )
            md5_hex = md5.hexdigest()
            sha_hex = sha256.hexdigest()
            meta = {
                "format": STORE_FORMAT,
                "key": object_key,
                "size": total,
                "md5": md5_hex,
                "sha256": sha_hex,
                "content_type": content_type,
                "inode": written.st_ino,
                "mtime_ns": written.st_mtime_ns,
            }
            try:
                self._atomic_write(
                    dir_fd,
                    META_PREFIX + leaf,
                    iter([json.dumps(meta, sort_keys=True).encode("utf-8")]),
                    object_key=object_key,
                    location=self._location(dirs, META_PREFIX + leaf),
                )
            except StorageError as exc:
                # The object is already in place; without metadata stat_object
                # falls back to a weak ETag. The bytes stay correct.
                log.warning("filesystem storage: metadata not written for %r: %s", object_key, exc)
            self._fsync_dir(dir_fd, object_key=object_key, location=location)
        finally:
            os.close(dir_fd)
        return total, md5_hex, sha_hex

    # -- lifecycle --------------------------------------------------------

    def ensure_bucket(self) -> None:
        """Create or validate the store, collect stale temp files, and probe it.

        Called at API startup (and by legacy upload paths). The full check
        runs once per root per process; later calls only confirm the store is
        still there.
        """
        with _INIT_LOCK:
            if self._root in _INITIALISED_ROOTS and os.path.isdir(self._objects):
                return
            self._initialise_root()
            self.collect_stale_temp_files()
            self.probe()
            _INITIALISED_ROOTS.add(self._root)

    ensure_root = ensure_bucket

    def _initialise_root(self) -> None:
        try:
            os.makedirs(self._root, mode=0o700, exist_ok=True)
            st = os.lstat(self._root)
        except OSError as exc:
            raise StorageConfigurationError(
                "FILESYSTEM_ROOT cannot be created or read; check the path and the volume permissions"
            ) from _log_root_error(exc, self._root)
        if not stat.S_ISDIR(st.st_mode):
            raise StorageConfigurationError("FILESYSTEM_ROOT exists and is not a directory")
        self._tighten_mode(self._root, st)
        if not os.access(self._root, os.W_OK | os.X_OK):
            raise StorageConfigurationError(
                f"FILESYSTEM_ROOT is not writable by uid {os.geteuid()}; fix the volume ownership"
            )
        root_fd = self._open_root()
        try:
            entries = set(os.listdir(root_fd))
            if MARKER_NAME in entries:
                self._check_marker(root_fd)
            else:
                foreign = entries - _ADOPTABLE_ENTRIES
                foreign = {e for e in foreign if not e.startswith((TEMP_PREFIX, PROBE_PREFIX))}
                if foreign:
                    raise StorageConfigurationError(
                        "FILESYSTEM_ROOT is not empty and has no aihub-store.json marker; refusing to "
                        "adopt a directory that is not an AI Asset Hub store"
                    )
                # Marker first, then objects/: a crash in between leaves a store
                # that the next start completes instead of refusing.
                marker = {
                    "format": STORE_FORMAT,
                    "kind": "ai-asset-hub-filesystem-store",
                    "layout": "objects/<encoded dir>/.../=<encoded leaf>; see docs/explanation/filesystem-backend.md",
                }
                self._atomic_write(
                    root_fd,
                    MARKER_NAME,
                    iter([json.dumps(marker, sort_keys=True, indent=2).encode("utf-8") + b"\n"]),
                    object_key=None,
                    location=os.path.join(self._root, MARKER_NAME),
                )
                self._fsync_dir(root_fd, object_key=None, location=self._root)
            try:
                os.mkdir(OBJECTS_DIR, 0o700, dir_fd=root_fd)
            except FileExistsError:
                pass
            objects_st = os.stat(OBJECTS_DIR, dir_fd=root_fd, follow_symlinks=False)
            if not stat.S_ISDIR(objects_st.st_mode):
                raise StorageConfigurationError("the store's objects entry is not a directory")
            self._tighten_mode(self._objects, objects_st)
            self._fsync_dir(root_fd, object_key=None, location=self._root)
        except OSError as exc:
            raise _map_os_error(
                exc, op="initialise", object_key=None, location=self._root, missing_is_not_found=False
            ) from exc
        finally:
            os.close(root_fd)

    def _check_marker(self, root_fd: int) -> None:
        try:
            fd = os.open(MARKER_NAME, _READ_FLAGS, dir_fd=root_fd)
            with os.fdopen(fd, "rb") as fh:
                marker = json.loads(fh.read(64 * 1024) or b"{}")
        except (OSError, ValueError) as exc:
            raise StorageConfigurationError("the store's aihub-store.json marker is unreadable") from exc
        if not isinstance(marker, dict) or marker.get("format") != STORE_FORMAT:
            raise StorageConfigurationError(
                f"the store's aihub-store.json names format {marker.get('format') if isinstance(marker, dict) else None!r}; "
                f"this Hub reads format {STORE_FORMAT}"
            )

    @staticmethod
    def _tighten_mode(path: str, st: os.stat_result) -> None:
        mode = stat.S_IMODE(st.st_mode)
        if not mode & 0o077:
            return
        if st.st_uid == os.geteuid():
            os.chmod(path, 0o700)
            log.info("filesystem storage: tightened %s to mode 0700 (was %o)", path, mode)
        else:
            # A volume root owned by another uid (fsGroup, root-owned mount).
            # Content stays private: objects/ and every file below are 0700/0600.
            log.warning(
                "filesystem storage: %s is mode %o and owned by uid %d; content below it is still 0700/0600",
                path,
                mode,
                st.st_uid,
            )

    def collect_stale_temp_files(self, *, now: float | None = None) -> int:
        """Remove ``.tmp-`` files (and orphaned ``.meta-`` files) older than the age limit."""
        cutoff = (_now() if now is None else now) - self._temp_max_age
        removed = 0
        try:
            for _dirpath, _dirnames, filenames, dir_fd in os.fwalk(self._objects, follow_symlinks=False):
                names = set(filenames)
                for name in filenames:
                    stale_temp = name.startswith(TEMP_PREFIX)
                    orphan_meta = name.startswith(META_PREFIX) and (
                        DATA_PREFIX + name[len(META_PREFIX) :]
                    ) not in names
                    if not (stale_temp or orphan_meta):
                        continue
                    try:
                        st = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
                        if stat.S_ISREG(st.st_mode) and st.st_mtime < cutoff:
                            os.unlink(name, dir_fd=dir_fd)
                            removed += 1
                    except FileNotFoundError:
                        continue
        except OSError as exc:
            raise _map_os_error(
                exc, op="cleanup", object_key=None, location=self._objects, missing_is_not_found=False
            ) from exc
        if removed:
            log.info("filesystem storage: removed %d stale temporary file(s)", removed)
        return removed

    def probe(self) -> None:
        """Write, read back and delete a small file through the atomic write path."""
        payload = secrets.token_bytes(16)
        name = PROBE_PREFIX + secrets.token_hex(8)
        root_fd = self._open_root()
        try:
            self._atomic_write(
                root_fd, name, iter([payload]), object_key=None, location=os.path.join(self._root, name)
            )
            try:
                fd = os.open(name, _READ_FLAGS, dir_fd=root_fd)
                with os.fdopen(fd, "rb") as fh:
                    echoed = fh.read()
            finally:
                try:
                    os.unlink(name, dir_fd=root_fd)
                except FileNotFoundError:
                    pass
            if echoed != payload:
                raise StorageUnavailableError("filesystem store probe read back different bytes")
            self._fsync_dir(root_fd, object_key=None, location=self._root)
        except OSError as exc:
            raise _map_os_error(
                exc, op="probe", object_key=None, location=self._root, missing_is_not_found=False
            ) from exc
        finally:
            os.close(root_fd)

    def health_check(self) -> dict[str, int | str]:
        """Readiness: the store exists, is initialised and accepts a write/read/delete."""
        fd = self._open_objects()
        os.close(fd)
        self.probe()
        return {"status": "ok", "free_bytes": self.free_bytes(), "min_free_bytes": self._min_free}

    # -- StorageBackend ---------------------------------------------------

    @staticmethod
    def _refuse_kms(kms_key_reference: str | None) -> None:
        if (kms_key_reference or "").strip():
            raise StorageConfigurationError(
                "the filesystem storage backend cannot apply a customer-managed key; this organisation "
                "has a kms_key_reference, so store its content on an S3 backend with SSE-KMS"
            )

    def put_object(
        self,
        object_key: str,
        data: BinaryIO,
        size: int,
        content_type: str = "application/octet-stream",
        *,
        kms_key_reference: str | None = None,
    ) -> None:
        self._refuse_kms(kms_key_reference)
        _encoded_parts(object_key)
        if size < 0:
            raise StorageConfigurationError("size must be non-negative")
        self.check_free_space(size)

        def exact() -> Iterator[bytes]:
            remaining = size
            while remaining > 0:
                chunk = data.read(min(_READ_CHUNK, remaining))
                if not chunk:
                    raise StorageUnavailableError(
                        f"short read for {object_key!r}: expected {size} bytes, got {size - remaining}"
                    )
                remaining -= len(chunk)
                yield chunk

        self._store(object_key, exact(), content_type=content_type, streaming_check_every=None)

    def put_object_streaming(
        self,
        object_key: str,
        data: BinaryIO,
        *,
        content_type: str = "application/octet-stream",
        part_size: int | None = None,
        kms_key_reference: str | None = None,
    ) -> tuple[int, str]:
        self._refuse_kms(kms_key_reference)
        _encoded_parts(object_key)
        part = part_size or settings.content_upload_part_size_bytes
        if part <= 0:
            raise StorageConfigurationError("part_size must be positive")
        # Unknown length: refuse only if the volume is already below its reserve,
        # then re-check once per part so a long stream stops at the reserve.
        self.check_free_space(0)

        def chunks() -> Iterator[bytes]:
            while True:
                chunk = data.read(part)
                if not chunk:
                    return
                yield chunk

        size, _md5, sha_hex = self._store(
            object_key, chunks(), content_type=content_type, streaming_check_every=part
        )
        return size, sha_hex

    def get_presigned_download_url(self, object_key: str, expires_seconds: int | None = None) -> str:
        ttl = expires_seconds if expires_seconds is not None else settings.content_presign_download_ttl_seconds
        return _presigned_url("GET", object_key, int(ttl))

    def get_presigned_upload_url(self, object_key: str, expires_seconds: int | None = None) -> str:
        ttl = expires_seconds if expires_seconds is not None else settings.content_presign_upload_ttl_seconds
        return _presigned_url("PUT", object_key, int(ttl))

    def _lstat_data(self, object_key: str) -> tuple[int, list[str], str, os.stat_result]:
        dirs, leaf = _encoded_parts(object_key)
        data_name = DATA_PREFIX + leaf
        location = self._location(dirs, data_name)
        dir_fd = self._open_parent(dirs, create=False, object_key=object_key)
        try:
            st = os.stat(data_name, dir_fd=dir_fd, follow_symlinks=False)
        except OSError as exc:
            os.close(dir_fd)
            raise _map_os_error(
                exc, op="stat", object_key=object_key, location=location, missing_is_not_found=True
            ) from exc
        if stat.S_ISLNK(st.st_mode):
            os.close(dir_fd)
            log.warning("filesystem storage: refusing symbolic link at %s", location)
            raise StorageConfigurationError(f"refused a symbolic link inside the filesystem store for {object_key!r}")
        if not stat.S_ISREG(st.st_mode):
            os.close(dir_fd)
            log.warning("filesystem storage: not a regular file at %s", location)
            raise StorageConfigurationError(f"unexpected entry type inside the filesystem store for {object_key!r}")
        return dir_fd, dirs, leaf, st

    def _read_meta(self, dir_fd: int, leaf: str) -> dict | None:
        try:
            fd = os.open(META_PREFIX + leaf, _READ_FLAGS, dir_fd=dir_fd)
        except OSError:
            return None
        try:
            with os.fdopen(fd, "rb") as fh:
                st = os.fstat(fh.fileno())
                if not stat.S_ISREG(st.st_mode):
                    return None
                meta = json.loads(fh.read(64 * 1024))
        except (OSError, ValueError):
            return None
        return meta if isinstance(meta, dict) else None

    def stat_object(self, object_key: str) -> tuple[int, str | None]:
        """Return ``(size, etag)``.

        ETag: the MD5 of the bytes, computed while they were written, when the
        ``.meta-`` file describes this exact file (same inode, size and mtime).
        Otherwise (an object copied in by hand, restored without its metadata,
        or replaced by a concurrent writer before its metadata landed) a weak
        ``W/"<size hex>-<mtime_ns hex>"``.
        """
        dir_fd, _dirs, leaf, st = self._lstat_data(object_key)
        try:
            meta = self._read_meta(dir_fd, leaf)
        finally:
            os.close(dir_fd)
        if (
            meta is not None
            and meta.get("inode") == st.st_ino
            and meta.get("size") == st.st_size
            and meta.get("mtime_ns") == st.st_mtime_ns
            and isinstance(meta.get("md5"), str)
        ):
            return int(st.st_size), meta["md5"]
        return int(st.st_size), f'W/"{st.st_size:x}-{st.st_mtime_ns:x}"'

    def iter_object_chunks(
        self,
        object_key: str,
        *,
        chunk_size: int = 8 * 1024 * 1024,
        offset: int = 0,
        length: int | None = None,
    ) -> Iterator[bytes]:
        """Open the object now (errors surface before streaming), then yield chunks.

        Range semantics follow the S3 adapter: ``offset`` is 0-based, ``length``
        ``None`` reads to the end, a length past the end is clamped, ``length=0``
        yields nothing, and an ``offset`` at or past the end of a non-empty
        object raises :class:`StorageInvalidRangeError` (S3 ``InvalidRange``).
        The open descriptor pins the file, so a concurrent replace or delete
        never produces a torn read.
        """
        if chunk_size <= 0:
            raise StorageConfigurationError("chunk_size must be positive")
        if offset < 0:
            raise StorageConfigurationError("offset must be non-negative")
        if length is not None and length < 0:
            raise StorageConfigurationError("length must be non-negative")
        dirs, leaf = _encoded_parts(object_key)
        data_name = DATA_PREFIX + leaf
        location = self._location(dirs, data_name)
        dir_fd = self._open_parent(dirs, create=False, object_key=object_key)
        try:
            fd = os.open(data_name, _READ_FLAGS, dir_fd=dir_fd)
        except OSError as exc:
            raise _map_os_error(
                exc, op="read", object_key=object_key, location=location, missing_is_not_found=True
            ) from exc
        finally:
            os.close(dir_fd)
        fh = os.fdopen(fd, "rb", buffering=0)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise StorageConfigurationError(
                    f"unexpected entry type inside the filesystem store for {object_key!r}"
                )
            size = st.st_size
            if length != 0 and offset >= size and not (offset == 0 and size == 0):
                raise StorageInvalidRangeError(
                    f"range starts at byte {offset} but {object_key!r} is {size} bytes"
                )
            if offset:
                fh.seek(offset)
        except BaseException:
            fh.close()
            raise
        return self._chunks(fh, chunk_size=chunk_size, length=length, object_key=object_key, location=location)

    @staticmethod
    def _chunks(fh, *, chunk_size: int, length: int | None, object_key: str, location: str) -> Iterator[bytes]:
        remaining = length
        try:
            while True:
                read_size = chunk_size
                if remaining is not None:
                    if remaining <= 0:
                        break
                    read_size = min(chunk_size, remaining)
                try:
                    chunk = fh.read(read_size)
                except OSError as exc:
                    raise _map_os_error(
                        exc, op="read", object_key=object_key, location=location, missing_is_not_found=False
                    ) from exc
                if not chunk:
                    break
                if remaining is not None:
                    remaining -= len(chunk)
                yield chunk
        finally:
            fh.close()

    def remove_object(self, object_key: str) -> None:
        """Delete the object. A missing object is a success, as in the S3 adapter."""
        dirs, leaf = _encoded_parts(object_key)
        data_name = DATA_PREFIX + leaf
        location = self._location(dirs, data_name)
        try:
            dir_fd = self._open_parent(dirs, create=False, object_key=object_key)
        except StorageObjectNotFoundError:
            return
        try:
            try:
                st = os.stat(data_name, dir_fd=dir_fd, follow_symlinks=False)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                log.warning("filesystem storage: refusing to delete non-regular entry at %s", location)
                raise StorageConfigurationError(
                    f"unexpected entry type inside the filesystem store for {object_key!r}"
                )
            for name in (data_name, META_PREFIX + leaf):
                try:
                    os.unlink(name, dir_fd=dir_fd)
                except FileNotFoundError:
                    pass
            self._fsync_dir(dir_fd, object_key=object_key, location=location)
        except OSError as exc:
            raise _map_os_error(
                exc, op="delete", object_key=object_key, location=location, missing_is_not_found=False
            ) from exc
        finally:
            os.close(dir_fd)


def _log_root_error(exc: OSError, path: str) -> OSError:
    log.warning("filesystem storage: %s: %s", path, exc)
    return exc
