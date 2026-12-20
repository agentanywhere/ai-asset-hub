# Run without an object store

**Goal:** run the Hub with uploaded content kept in a directory on a volume,
using the `filesystem` storage backend, so no SeaweedFS or other object-store
container is needed.

**Use this for** a laptop, a demo, an evaluation, or a small install on one
machine. It runs exactly one API replica, keeps one copy of each file, and
cannot apply customer-managed keys. For production at scale keep the object
store; the limits are in
[The filesystem storage backend](../explanation/filesystem-backend.md#what-it-does-not-do).

**Status of these steps.** The backend itself is covered by automated tests that run in CI against a real directory. The commands below, and `docker-compose.lite.yml`, have been traced against the files but not yet run end to end on a clean machine; if one fails, please report it.

**Prerequisites:** Docker with Compose v2 and about 4 GB of memory for Docker,
or, for Kubernetes, a cluster with a ReadWriteOnce storage class (not NFS).
Ports 9000, 9001 and 9432 must be free: stop the default stack first
(`make down`), because the lite file uses the same host ports.

## Contents

- [With Docker Compose](#with-docker-compose)
- [With Helm](#with-helm)
- [On your own deployment](#on-your-own-deployment)
- [Check that it worked](#check-that-it-worked)
- [If it did not work](#if-it-did-not-work)
- [Back up and move back to an object store](#back-up-and-move-back-to-an-object-store)

## With Docker Compose

`docker-compose.lite.yml` runs `db` (Postgres), `redis`, `api` and `frontend`.
There is no `seaweedfs` service; the API stores content in the named volume
`hubobjects`, mounted at `/app/data/objects`. The project name is fixed to
`aihub-lite`, so its volumes are separate from the default stack's.

1. Build and start it from the repository root:

   ```sh
   docker compose -f docker-compose.lite.yml up -d --build
   ```

   It sets `DEFAULT_STORAGE_BACKEND=filesystem` and
   `FILESYSTEM_ROOT=/app/data/objects`, and keeps the development defaults of
   `docker-compose.yml` (`ALLOW_INSECURE_DEFAULTS=true`, seeded demo data,
   `admin@localhost` / `admin-change-me`). It is not a production file.

2. Wait until the API reports ready. Its healthcheck calls
   `/api/health/ready`, which probes the store:

   ```sh
   until curl -sf http://localhost:9001/api/health/ready >/dev/null; do sleep 3; done
   ```

3. Open the UI at <http://localhost:9000>, or use the API at
   <http://localhost:9001>.

4. Stop it with `docker compose -f docker-compose.lite.yml down`. Content stays
   in the `hubobjects` volume and the catalogue in `pgdata`;
   `docker compose -f docker-compose.lite.yml down -v` deletes both.

To change the free-space reserve, set `FILESYSTEM_MIN_FREE_BYTES` in the shell
or in `.env` before `up` (the default is 536870912, 512 MiB).

## With Helm

The chart's `filesystemStorage` values add a ReadWriteOnce
PersistentVolumeClaim for the content, kept on `helm uninstall`. Disable the
bundled object store at the same time:

```sh
helm install hub deploy/helm/ai-asset-hub -f my-values.yaml \
  --set filesystemStorage.enabled=true \
  --set minio.enabled=false
```

`my-values.yaml` holds the secrets described in
[Deploy with Helm](deploy-with-helm.md). The chart refuses
`api.replicaCount` above 1 with filesystem storage, switches the Deployment to
the `Recreate` strategy, and points the readiness probe at
`/api/health/ready`. The keys are listed in
[Helm values](../reference/helm-values.md#filesystem-storage).

## On your own deployment

Set three things on the API container and mount a persistent volume:

```sh
DEFAULT_STORAGE_BACKEND=filesystem
FILESYSTEM_ROOT=/app/data/objects      # absolute; on a persistent, local volume
API_PUBLIC_URL=https://hub.example.com # the address clients use for the API
```

The directory must be writable by the API user (uid 10001 in the shipped
image, where `/app/data/objects` already exists with that owner). It may be
empty or missing; a directory that already holds other files is refused. The
presigned download and upload URLs point at `API_PUBLIC_URL`, so it must be
reachable by the clients that use them. `MINIO_*` settings are not needed.
Every setting is in [Configuration](../CONFIGURATION.md#database-cache-and-object-storage).

## Check that it worked

1. Readiness includes the store:

   ```sh
   curl -s http://localhost:9001/api/health/ready
   ```

   It prints `{"status":"ready","database":"ok","storage":"ok"}`.

2. Upload a file and read it back. Using the token, model and version from
   [Getting started](../QUICKSTART.md#3-get-a-token) (steps 3 and 4):

   ```sh
   echo "lite stack test" > /tmp/lite.bin
   curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/upload" \
     -H "Authorization: Bearer $TOKEN" -F "file=@/tmp/lite.bin" | python3 -m json.tool
   curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/verify" \
     -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
   ```

   The verify response has `"ok": true` and `"checksum_match": true`.

3. Fetch it through a presigned URL, which the API serves for this backend:

   ```sh
   URL=$(curl -s "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/download-url" \
     -H "Authorization: Bearer $TOKEN" | python3 -c 'import sys,json; print(json.load(sys.stdin)["url"])')
   curl -s "$URL"
   ```

   It prints `lite stack test`. The URL starts with
   `http://localhost:9001/api/v1/storage/filesystem/object?`.

4. See the file on the volume:

   ```sh
   docker compose -f docker-compose.lite.yml exec api \
     sh -c 'cat /app/data/objects/aihub-store.json; ls -lR /app/data/objects/objects | head -20'
   ```

   The upload is `objects/models/<model id>/versions/<version id>/=lite.bin`,
   mode `-rw-------`.

## If it did not work

| symptom | cause and fix |
|---|---|
| the API exits with `invalid storage configuration: DEFAULT_STORAGE_BACKEND=filesystem needs FILESYSTEM_ROOT` | set `FILESYSTEM_ROOT` to an absolute path |
| the API exits with `FILESYSTEM_ROOT is not empty and has no aihub-store.json marker` | the directory holds other files; point `FILESYSTEM_ROOT` at an empty directory or a Hub store |
| the API exits with `FILESYSTEM_ROOT is not writable by uid 10001` | fix the volume ownership (`chown 10001:10001`), or use a named volume, which takes its owner from the image |
| `/api/health/ready` answers 503 `storage_unavailable` | the volume is missing, read-only or full; the API log names the path and the error |
| uploads fail with HTTP 507 `storage.insufficient_space` | the volume is below `FILESYSTEM_MIN_FREE_BYTES`; free space or grow the volume |
| an upload fails with HTTP 400 `storage.invalid_key` | the file name cannot be stored safely (for example `..`); rename the file |
| a presigned URL answers 403 `storage.presigned_url_expired` | ask for a new URL; lifetimes are `CONTENT_PRESIGN_DOWNLOAD_TTL_SECONDS` and `CONTENT_PRESIGN_UPLOAD_TTL_SECONDS` |
| a presigned URL does not connect | `API_PUBLIC_URL` is not an address the client can reach |
| an upload fails with `cannot apply a customer-managed key` | the organisation has a `kms_key_reference`; that needs an S3 store with `MINIO_SSE_KMS_ENABLED` |
| Compose reports `port is already allocated` | the default stack is still running: `make down` |

More symptoms are in [Troubleshooting](../TROUBLESHOOTING.md).

## Back up and move back to an object store

Back up the store directory together with Postgres, as described in
[Back up, restore and upgrade](../BACKUP-AND-UPGRADE.md#filesystem-store).

There is no migration tool between backends. To move to an object store, copy
each object to the same key in the bucket (the key is the path below
`objects/` with the `=` and `%XX` encoding undone, or the `key` field of the
object's `.meta-` file), then switch `DEFAULT_STORAGE_BACKEND` to `s3`. Versions
whose `storage_backend` column is empty follow the deployment default, so the
catalogue needs no change. Test this on a copy first.
