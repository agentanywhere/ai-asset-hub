# The filesystem storage backend

The Hub normally keeps uploaded content in an object store: the bundled
SeaweedFS, another S3-compatible service, or Azure Blob Storage. The
`filesystem` backend keeps it in a directory instead, so a development box, an
evaluation install or a small single-node deployment can run with no
object-store container at all. It is opt-in
(`DEFAULT_STORAGE_BACKEND=filesystem`); nothing changes for a deployment that
does not select it.

This page explains how it works and where it stops. To set it up, follow
[Run without an object store](../how-to/run-without-an-object-store.md). The
settings are in [Configuration](../CONFIGURATION.md#database-cache-and-object-storage).
The code is `backend/app/core/storage/filesystem.py` and the presigned-URL
routes are in `backend/app/api/storage_filesystem_api.py`.

## Contents

- [When to use it, and when not](#when-to-use-it-and-when-not)
- [On-disk layout](#on-disk-layout)
- [From key to file name](#from-key-to-file-name)
- [Writes: atomic and durable](#writes-atomic-and-durable)
- [Reads, ranges, stat and ETags](#reads-ranges-stat-and-etags)
- [Presigned URLs](#presigned-urls)
- [Security](#security)
- [Errors](#errors)
- [Free space](#free-space)
- [Startup and readiness](#startup-and-readiness)
- [What it does not do](#what-it-does-not-do)

## When to use it, and when not

Use it when one machine runs the whole Hub and you would rather not run, secure
and back up a separate object store: a laptop, a demo, an evaluation, a small
team on one server.

Do not use it when you need more than one API replica, replication, erasure
coding, or customer-managed encryption keys. SeaweedFS or another S3-compatible
store remains the recommended choice for production at scale. Every limit is
listed under [What it does not do](#what-it-does-not-do).

## On-disk layout

Store format 1. Everything lives under `FILESYSTEM_ROOT`:

```text
<FILESYSTEM_ROOT>/                     0700 when the Hub created it
  aihub-store.json                     marker: {"format": 1, "kind": "ai-asset-hub-filesystem-store", ...}
  objects/                             0700
    models/<asset id>/versions/<version id>/
      =weights.bin                     the object's bytes, 0600
      .meta-weights.bin                JSON: key, size, md5, sha256, content_type, inode, mtime_ns
      .tmp-<32 hex>                    a write in progress (renamed or removed when it ends)
```

An uploaded object with the key `models/abc/versions/v1/weights.bin` is the
file `objects/models/abc/versions/v1/=weights.bin`. Directories are created
with mode 0700 and files with mode 0600. Directories emptied by deletes are
left in place; they are harmless and cost one inode each.

The marker file lets the Hub tell its own store from any other directory. At
startup a `FILESYSTEM_ROOT` that already holds files but no marker is refused
rather than adopted, so pointing the Hub at the wrong directory cannot scatter
content through it. The one entry tolerated in an unmarked directory is
`lost+found`, which a freshly formatted volume has.

For a backup, copy the whole root, marker and `.meta-` files included. The
`.meta-` files are what make ETags strong and record the key of any object
whose name had to be hashed (see below); a store restored without them still
works, with weak ETags. Postgres records each version's `storage_path` (the
key), so a restore needs the database and this directory from the same moment.
[Back up, restore and upgrade](../BACKUP-AND-UPGRADE.md#filesystem-store)
has the commands.

## From key to file name

The Hub's object keys come from `object_key_for` in
`backend/app/core/content_service.py`: `<family>s/<asset id>/versions/<version id>/<file name>`,
with `/` and `\` in the file name replaced by `_`. The backend does not trust
that, and maps any key by these rules:

1. **Refuse unsafe keys.** Empty keys, keys starting with `/`, keys containing
   NUL or `\`, keys with an empty segment (`a//b`, a trailing `/`), a `.` or
   `..` segment, invalid UTF-8, or more than 1024 bytes raise
   `StorageInvalidKeyError`, which the API returns as HTTP 400
   `storage.invalid_key`. An upload whose file name is literally `..` is
   refused this way; S3 would have stored it.
2. **Encode each segment.** The segment is taken as UTF-8 bytes. Every byte
   outside `a-z 0-9 . _ -`, and a leading `.`, becomes `%XX` with upper-case
   hex. Upper-case letters are escaped too (`M` is `%4D`). The mapping is
   one-to-one, and because the only upper-case characters left are the hex
   digits of escapes, two keys can never produce names that differ only in
   case. A case-insensitive volume (macOS, many Windows shares) therefore
   cannot merge two objects.
3. **Mark the leaf.** The last segment is stored as `=` + encoding. A key `a`
   and a key `a/b` can then both exist (`=a` is a file, `a` a directory), as
   they can in S3.
4. **Hash what is too long.** An encoded segment longer than 200 bytes is
   replaced by `~` + the SHA-256 of the raw segment, so no name approaches the
   255-byte limit of common file systems. The `.meta-` file records the full
   key, which is how such an object is identified after a restore.

`=`, `~` and `%` never survive encoding as literal characters and an encoded
segment never begins with `.`, so object files, hashed names, directories and
the Hub's own `.tmp-`, `.meta-` and `.probe-` files cannot collide. A key
cannot name a path outside the store: the segments that would (`..`, absolute
paths, backslashes) are refused, and every other byte is escaped. The code
checks containment once more before it touches the disk.

The unit tests in `backend/tests/unit/test_filesystem_backend.py` generate
thousands of random and hostile keys (Unicode, control characters, `%`, `=`,
`~`, dot segments, very long segments) and assert that each one is refused or
stays inside the root, round-trips, and collides with no other key, including
after case folding.

## Writes: atomic and durable

Every write, whether of known size (`put_object`) or a stream of unknown length
(`put_object_streaming`, used by uploads through the API and by the retrieval
worker), follows the same path:

1. Open the destination directory without following links, creating missing
   directories with mode 0700.
2. Create `.tmp-<32 random hex>` in that directory with
   `O_CREAT | O_EXCL | O_NOFOLLOW`, mode 0600.
3. Write the bytes in parts, computing SHA-256 and MD5 as they go.
4. `fsync` the file, `rename` it over `=<leaf>`, write the `.meta-` file the
   same way, then `fsync` the directory.

Until the rename, no reader can see the object. If the client disconnects, the
source stream raises, the disk fills or `fsync` fails, the temporary file is
removed and the error propagates; a previous object under the same key is left
untouched. A presigned `PUT` whose body is shorter or longer than its
`Content-Length` is aborted the same way, so a truncated upload never replaces
good content. Temporary files left by a crash (power loss, `kill -9`) are
removed when the API next starts, once older than
`FILESYSTEM_TEMP_MAX_AGE_SECONDS` (24 hours by default, at least one hour, so
an upload still running in another worker process is not collected).

Two writers to the same key race on the rename and the last one wins. A reader
holds an open descriptor on the file it started reading, so it sees one
complete version, never a mix; a delete during a read does not cut the read
short either.

If the object has been renamed into place but the directory `fsync` then
fails, the call reports an error although the new bytes may be visible. An S3
request that times out after the server committed has the same ambiguity.

## Reads, ranges, stat and ETags

`iter_object_chunks(key, offset, length)` has the S3 adapter's semantics:
`offset` is zero-based, `length=None` reads to the end, a length past the end
is clamped, `length=0` yields nothing, and an offset at or past the end of a
non-empty object raises `StorageInvalidRangeError`. That class is a subclass of
`StorageUnavailableError`, the class the S3 adapter raises for S3's
`InvalidRange`, so existing handlers keep working. Callers never reach it with
a bad client range: the content download routes parse `Range` first
(`parse_bytes_range`) and answer HTTP 416 `content.range_unsatisfiable`. The
backend opens the file before returning the iterator, so a missing object is
reported before a streaming response starts.

`stat_object` returns the size and an ETag:

- **Strong ETag:** the MD5 of the bytes, computed during the write (never by
  re-reading), when the `.meta-` file describes this exact file: same inode,
  size and modification time in nanoseconds. That binding means a stale
  metadata file (left by a concurrent writer, or by a hand-copied file) is
  ignored instead of trusted.
- **Weak ETag:** otherwise, `W/"<size in hex>-<mtime_ns in hex>"`. Objects
  copied in by hand or restored without their `.meta-` files get this.

Deleting a missing object succeeds, as with S3.

## Presigned URLs

The Hub hands out presigned URLs in four places: `GET …/content/download-url`
on every asset family (the SDK's `presign_*_download`), the module
`GET /api/v1/modules/{id}/versions/{vid}/download-url` behind the module
page's download button, the legacy `GET /api/v1/artifacts/{id}/download-url`
behind the artefact download button when no version is chosen, and
`POST …/content/presign-upload` (the SDK's `presign_model_upload`, followed by
`commit_model_upload`).

The simplest design would have been for the backend to refuse presigned URLs
and let callers use the routes that stream through the API. That covers the
content download route, but not the module and legacy artefact download
buttons, which open the returned URL directly and have no streaming
counterpart, nor the presigned upload and commit flow that the SDK exposes.
Refusing would have broken those. So the API serves short-lived signed URLs
itself:

- `GET /api/v1/storage/filesystem/object?key=…&expires=…&signature=…` streams
  the object, honouring a single `Range` header (HTTP 206, or 416 with
  `Content-Range: bytes */<size>`).
- `PUT` on the same path stores the request body under the key, atomically.
  With `Content-Length` it checks free space first and refuses a body of
  another length.

The URL is `API_PUBLIC_URL` + `API_V1_PREFIX` + that path, so set
`API_PUBLIC_URL` to the address clients use to reach the API. The signature is
HMAC-SHA256 over `METHOD \n expires \n key`, keyed with a value derived from
`SECRET_KEY` (an HMAC of a fixed context label, so the raw `SECRET_KEY` used
for access tokens is never the URL key). It binds:

- the **method**: a download URL cannot upload and an upload URL cannot
  download (HTTP 403 `storage.presigned_url_invalid`);
- the **key**: no URL reaches another object;
- the **expiry**: after `expires` (Unix seconds) the URL is refused (HTTP 403
  `storage.presigned_url_expired`). Lifetimes come from
  `CONTENT_PRESIGN_DOWNLOAD_TTL_SECONDS` and
  `CONTENT_PRESIGN_UPLOAD_TTL_SECONDS` and cannot exceed seven days, the S3
  limit.

Signatures are compared in constant time before the expiry is examined. There
is no clock-skew allowance: the same deployment signs and checks the URL, and
the backend is single node, so one clock is involved. Rotating `SECRET_KEY`
invalidates every outstanding URL. As with S3, a URL can be used any number of
times until it expires, it carries no user identity (the signature is the
credential), and an upload URL does not bind the size or digest of the body;
the commit step and `…/content/verify` check those. The routes answer 404
`storage.filesystem_not_configured` unless `FILESYSTEM_ROOT` is set.

## Security

- **No links followed.** Every directory below the root is opened relative to
  its parent's descriptor with `O_NOFOLLOW`, and files are opened or examined
  the same way. A symbolic link anywhere inside the store, to a directory or a
  file, is refused (`StorageConfigurationError`) rather than followed, so a
  planted link cannot expose or overwrite a file elsewhere. A write over a
  planted link replaces the link, not its target. A FIFO or device in place of
  an object is refused without blocking. The root itself is resolved once with
  `realpath`, so an operator may reach it through a link; the directories
  above the root are trusted.
- **Permissions.** The root is created 0700 (and tightened to 0700 if the Hub
  owns it and it is looser), `objects/` and everything under it is 0700 or
  0600. When the volume root belongs to another user (a Kubernetes `fsGroup`
  mount, for example) the Hub leaves its mode alone and logs it; content
  stays private because `objects/` is the Hub's.
- **No paths in responses.** Error messages name the object key, never a file
  system path. Paths go to the API log.
- **No encryption at rest.** Anyone with root on the host, or the API's uid,
  can read the files. Use an encrypted volume where that matters. A
  `kms_key_reference` on an organisation is refused rather than ignored (see
  below).

## Errors

The backend maps operating-system errors into the storage taxonomy in
`backend/app/core/storage/base.py`:

| condition | class | API response |
|---|---|---|
| object or parent directory missing (on read) | `StorageObjectNotFoundError` (also a `FileNotFoundError`) | handled as for S3; the presigned `GET` answers HTTP 404 `storage.object_not_found` |
| `ENOSPC`, `EDQUOT`, or the free-space reserve | `StorageInsufficientSpaceError` (a `StorageUnavailableError`) | HTTP 507 `storage.insufficient_space` |
| `EIO`, `EROFS`, `EACCES`, `EPERM`, anything else | `StorageUnavailableError` | HTTP 500 |
| unsafe key, or a name the volume cannot hold (`ENAMETOOLONG`) | `StorageInvalidKeyError` | HTTP 400 `storage.invalid_key` |
| a symbolic link, FIFO or other unexpected entry inside the store | `StorageConfigurationError` | HTTP 500 |
| range starting at or past the end | `StorageInvalidRangeError` | not reached: routes answer 416 first |

## Free space

`FILESYSTEM_MIN_FREE_BYTES` (512 MiB by default) is a reserve kept free on the
store's volume, read with `statvfs`. A write of known size (a presigned `PUT`
with `Content-Length`, the legacy artefact upload) is refused before any byte
is written if it would cross the reserve. A stream of unknown length is
refused at the start if the volume is already below the reserve, and checked
again after every part (`CONTENT_UPLOAD_PART_SIZE_BYTES`); when it crosses the
reserve, or the disk is full, it fails with `StorageInsufficientSpaceError`
and leaves nothing behind. The reserve applies to the whole volume, so
Postgres or logs on the same disk count against it.

## Startup and readiness

When the API starts (outside `TESTING`) it validates the settings and refuses
to start, in debug mode too, if `DEFAULT_STORAGE_BACKEND=filesystem` has no
`FILESYSTEM_ROOT`, the root is relative or `/`, the reserve is negative, or the
temporary-file age is below an hour. It then creates or checks the root and
its marker, removes stale temporary files, and writes, reads back and deletes
a probe file. Any failure stops the start with a message.

`GET /api/health/ready` repeats the probe on every call when the filesystem
backend is the default, and answers HTTP 503 `storage_unavailable` if the
store is missing or will not take a write, adding `"storage": "ok"` to the
body when it is healthy. With any other backend its response is unchanged. The
unused `MINIO_*` credential defaults are not counted as insecure defaults on a
filesystem deployment.

## What it does not do

These are inherent to keeping content in one local directory. Each fails
loudly instead of degrading quietly:

- **One node, one API replica.** There is no cross-host locking, so the Helm
  chart refuses `api.replicaCount` above 1 with `filesystemStorage.enabled`.
  Several worker processes on one host are fine.
- **No ReadWriteMany or NFS volume.** Not supported. The design relies on
  `O_EXCL`, `rename` and directory `fsync` behaving as on a local file system,
  and on one clock; NFS client caching and its weaker `fsync` and rename
  guarantees across clients would need their own design and tests, which this
  repository does not have.
- **No replication, no erasure coding.** One disk holds one copy. Back it up.
- **No customer-managed keys.** A write with an organisation `kms_key_reference`
  raises `StorageConfigurationError`; S3 with `MINIO_SSE_KMS_ENABLED` is the
  route for that.
- **No per-version bucket or region placement.** A version that names a bucket
  or region on the `filesystem` backend is refused
  (`backend/app/core/storage/placement.py`).
- **Presigned URLs go through the API.** Every byte of a presigned transfer
  passes through the API process, as it does for the content download route.
- **No object listing, versioning or lifecycle rules.** The storage contract
  has none of these, and the filesystem backend adds none.
