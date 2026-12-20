# Backup, restore and upgrade

This page covers what holds state in a Compose deployment, how to back it up
and restore it, and what actually happens when you move to a newer version.
Every command here uses service names, volumes and variables from
`docker-compose.yml` and `docker-compose.prod.yml`. Nothing below has been run
as a recorded drill in this repository; test the restore path on a copy before
you rely on it.

The examples use the production compose file. For the development or demo
stack, drop `-f docker-compose.prod.yml` (the service names are the same). The
production file needs `AIHUB_IMAGE_REGISTRY`, `AIHUB_IMAGE_REPOSITORY_API`,
`AIHUB_IMAGE_REPOSITORY_FRONTEND` and `AIHUB_IMAGE_TAG` set for every
`docker compose` command, including `exec` and `cp`, because compose
interpolates the whole file; see [DOCKER.md](DOCKER.md).

```sh
COMPOSE="docker compose -f docker-compose.prod.yml"
```

## Contents

- [What holds state](#what-holds-state)
- [Back up](#back-up)
- [Restore](#restore)
- [Upgrade](#upgrade)

## What holds state

| what | where | back it up |
|---|---|---|
| Catalogue, versions, lineage, audit events, users, API key hashes | Postgres, volume `pgdata` (service `db`) | yes: `pg_dump` |
| Uploaded content bytes | bucket `aihub` (the `MINIO_BUCKET` default) in SeaweedFS, volume `seaweedfsdata` (service `seaweedfs`) | yes: volume copy |
| Custody signing key | `HUB_SIGNING_KEY_B64URL` / `HUB_PUBLIC_KEY_B64URL` / `HUB_SIGNING_KID` if you set them; otherwise a PEM at `/app/.aihub/hub_signing_ed25519.pem` on volume `hubsigning` (production compose only) | yes, keep it separately and secret |
| Your `.env` | beside the compose file | yes, it holds `SECRET_KEY` and the passwords |
| Redis | no volume; rate-limit counters and the list of revoked access tokens | no; losing it re-admits logged-out tokens, and tokens revoked by a password change, until they expire (at most `ACCESS_TOKEN_EXPIRE_MINUTES`) |

If `DEFAULT_STORAGE_BACKEND` is `azure`, content lives in your Azure Blob
container instead of the bundled store, and you back that up with Azure's own tooling.
If it is `filesystem`, content lives in the `FILESYSTEM_ROOT` directory (volume
`hubobjects` in `docker-compose.lite.yml`) and there is no `seaweedfs` service;
see [Filesystem store](#filesystem-store).

The database and the object store must be restored from the same moment. A
database that references content the bucket does not hold, or the reverse, is
an inconsistent catalogue.

## Back up

### Postgres

`pg_dump` runs inside the `db` container, which already has `POSTGRES_USER` and
`POSTGRES_DB` in its environment:

```sh
$COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' \
  > aihub-db-$(date +%Y%m%d-%H%M%S).dump
```

### Object store bucket

This copies the SeaweedFS data volume, which holds the master, volume and
filer state together. Stop `seaweedfs` first so the copy is not taken
mid-write. `--volumes-from` works on a stopped container, and the Redis image
the compose file already pins provides `tar`:

```sh
$COMPOSE stop seaweedfs
docker run --rm --volumes-from "$($COMPOSE ps -q -a seaweedfs)" -v "$PWD":/backup \
  redis:7.2.10-alpine tar czf /backup/aihub-objects-$(date +%Y%m%d-%H%M%S).tgz -C /data .
$COMPOSE start seaweedfs
```

While the store is stopped the API cannot serve content, so schedule this.

### Filesystem store

With `DEFAULT_STORAGE_BACKEND=filesystem` the content is the directory
`FILESYSTEM_ROOT`: the `aihub-store.json` marker, and under `objects/` one
`=<name>` file per object beside its `.meta-<name>` file. Copy all of it,
hidden files included; the layout is described in
[The filesystem storage backend](explanation/filesystem-backend.md#on-disk-layout).

Take the copy while nothing writes, so that it matches the database dump:
either stop the API, or snapshot the volume (LVM, ZFS, a cloud disk snapshot)
at the same moment as the database. Files are only ever replaced by an atomic
rename, so a copy taken while the API runs never holds a half-written object,
but it can miss or include uploads that the database dump does not. For the
lite Compose file:

```sh
LITE="docker compose -f docker-compose.lite.yml"
$LITE stop api
docker run --rm --volumes-from "$($LITE ps -q -a api)" -v "$PWD":/backup \
  redis:7.2.10-alpine tar czf /backup/aihub-files-$(date +%Y%m%d-%H%M%S).tgz -C /app/data/objects .
$LITE start api
```

Leftover `.tmp-` files in the archive are harmless; the API removes them after
`FILESYSTEM_TEMP_MAX_AGE_SECONDS`. The files are not encrypted by the Hub, so
protect the archive like the database dump.

### The signing key

If you set the three `HUB_SIGNING_*` values in `.env`, the key is already in
your secret store; back up that store. Otherwise the API generated a key into
the `hubsigning` volume (production compose) or into the container's own
filesystem (development compose, see [QUICKSTART.md](QUICKSTART.md#8-about-the-demo-stacks-key-identifier)).
Copy the file out:

```sh
$COMPOSE cp api:/app/.aihub/hub_signing_ed25519.pem ./hub_signing_ed25519.pem
chmod 600 hub_signing_ed25519.pem
```

Store it away from the database and bucket backups. Losing the private key
does not stop your data loading, but every receipt already issued becomes
unverifiable, and the Hub then signs under a different identity
([DOCKER.md](DOCKER.md#generating-a-custody-signing-key)).

## Restore

Restore into a stack with the same image version as the backup came from.

```sh
$COMPOSE up -d db seaweedfs
$COMPOSE stop api frontend

# Postgres
$COMPOSE exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
  < aihub-db-YYYYMMDD-HHMMSS.dump

# Object store: replace the volume contents with the archive
$COMPOSE stop seaweedfs
docker run --rm --volumes-from "$($COMPOSE ps -q -a seaweedfs)" -v "$PWD":/backup \
  redis:7.2.10-alpine sh -c 'rm -rf /data/* /data/.[!.]* ; tar xzf /backup/aihub-objects-YYYYMMDD-HHMMSS.tgz -C /data'

$COMPOSE up -d
```

To restore the signing key, put the PEM back at `/app/.aihub/hub_signing_ed25519.pem`
on the `hubsigning` volume (or set the `HUB_SIGNING_*` values again) before
starting `api`, then confirm what is published:

```sh
python scripts/assert_hub_keys.py \
  --url https://hub.example.com/.well-known/hub-keys \
  --expected-kid hub-prod-2026
```

### Restoring a filesystem store

Restore the database as above, then replace the store directory with the
archive while the API is stopped, keeping ownership by the API user (uid 10001
in the shipped image):

```sh
LITE="docker compose -f docker-compose.lite.yml"
$LITE stop api
docker run --rm --volumes-from "$($LITE ps -q -a api)" -v "$PWD":/backup \
  redis:7.2.10-alpine sh -c 'rm -rf /app/data/objects/* /app/data/objects/.[!.]* ; \
    tar xzf /backup/aihub-files-YYYYMMDD-HHMMSS.tgz -C /app/data/objects && \
    chown -R 10001:10001 /app/data/objects && chmod 700 /app/data/objects'
$LITE start api
```

The API checks the marker and probes the store when it starts. Objects
restored without their `.meta-` files are served with weak ETags; run
`…/content/verify` on a version to have the Hub recompute its checksum.

## Upgrade

### What happens when a new API image starts

`backend/docker-entrypoint.sh` is the image entrypoint. On every start of the
`api` container it runs `alembic upgrade head`, then
`python scripts/check_schema_after_migrations.py`, then starts the server. There
is no separate migration step to run, and an upgrade is applied as soon as the
new image boots against your existing database. The same applies to a plain
restart: if the schema is already at head, `upgrade head` does nothing.

If a migration or the schema check fails, the container exits before serving.
The production compose file has `restart: always`, so it will keep retrying;
read `$COMPOSE logs api` rather than waiting.

### Sequence

1. Read [CHANGELOG.md](../CHANGELOG.md) for the version you are moving to.
2. Take a backup of the database, bucket and signing key (above). Migrations
   change the schema in place, so the database dump is your way back.
3. Get the new version of the repository (`git pull` or check out the tag you
   want).
4. Production compose: build the new images, tag them with a new
   `AIHUB_IMAGE_TAG`, push, then on the deploy host pull and start, as in
   [DOCKER.md](DOCKER.md#docker-composeprodyml-production):

   ```sh
   export AIHUB_IMAGE_TAG=the-new-tag
   $COMPOSE build
   $COMPOSE push
   $COMPOSE pull
   $COMPOSE up -d
   ```

   Development or demo stack: `docker compose up -d --build`.
5. Watch the migration run and check where the schema ended up:

   ```sh
   $COMPOSE logs -f api
   $COMPOSE exec api alembic current
   ```

   The log shows `Running database migrations (alembic upgrade head)...`.
6. Confirm the deployment: `/api/health` returns 200, `GET /api/v1/edition`
   reports the new `version`, and `scripts/assert_hub_keys.py` still passes
   against your public URL.

You can also run `make migrate` against a local checkout
(`cd backend && alembic upgrade head`), but that uses the database named by
your `DATABASE_URL`; for the Compose stack the entrypoint already does it.

### Moving content from the bundled MinIO to SeaweedFS

Releases before October 2026 bundled a MinIO server (service `minio`, volume
`miniodata`). The current files bundle SeaweedFS (service `seaweedfs`, volume
`seaweedfsdata`). SeaweedFS cannot read MinIO's on-disk format, so the upgrade
starts with an empty bucket and the objects have to be copied across over the
S3 API. The old volume is not touched, which is also your way back. This
sequence has not been run as a recorded drill in this repository; try it on a
copy first.

1. Back up the database and the old `miniodata` volume (the commands above,
   with the old service name `minio`).
2. Upgrade as below, but start only the store: `$COMPOSE up -d seaweedfs`.
3. Start the old server once more on the same network, against the old volume,
   and copy the bucket. `<project>` is the Compose project name (the directory
   name unless you set `-p`); `docker volume ls` and `docker network ls` show
   the exact names.

   ```sh
   NET=<project>_default
   docker run -d --name aihub-old-minio --network "$NET" \
     -v <project>_miniodata:/data \
     -e MINIO_ROOT_USER="$MINIO_ROOT_USER" -e MINIO_ROOT_PASSWORD="$MINIO_ROOT_PASSWORD" \
     pgsty/minio:RELEASE.2026-08-04T00-00-00Z server /data
   docker run --rm --network "$NET" \
     -e RCLONE_CONFIG_OLD_TYPE=s3 -e RCLONE_CONFIG_OLD_PROVIDER=Minio \
     -e RCLONE_CONFIG_OLD_ENDPOINT=http://aihub-old-minio:9000 \
     -e RCLONE_CONFIG_OLD_ACCESS_KEY_ID="$MINIO_ROOT_USER" \
     -e RCLONE_CONFIG_OLD_SECRET_ACCESS_KEY="$MINIO_ROOT_PASSWORD" \
     -e RCLONE_CONFIG_NEW_TYPE=s3 -e RCLONE_CONFIG_NEW_PROVIDER=SeaweedFS \
     -e RCLONE_CONFIG_NEW_ENDPOINT=http://seaweedfs:9000 \
     -e RCLONE_CONFIG_NEW_ACCESS_KEY_ID="$MINIO_ROOT_USER" \
     -e RCLONE_CONFIG_NEW_SECRET_ACCESS_KEY="$MINIO_ROOT_PASSWORD" \
     rclone/rclone:1.75.2 sync old:aihub new:aihub --checksum --progress
   docker rm -f aihub-old-minio
   ```

4. Start the rest (`$COMPOSE up -d`) and run `…/content/verify` on a few
   versions: it recomputes SHA-256 from the stored bytes and compares it with
   the checksum recorded at upload.
5. Remove `miniodata` only once you are satisfied.

With the Helm chart the object store is now the `<release>-seaweedfs`
StatefulSet with a new claim; the old `<release>-minio` claim is left in
place. Copy across the same way with an rclone pod in the namespace.

### Rollback limits

Rolling back is restoring, not reversing:

- Starting an older image against a database that a newer image has already
  migrated is not something this repository tests or documents as supported;
  the entrypoint only ever migrates forward.
- The migrations carry `downgrade()` functions, but some are deliberate
  no-ops: `backend/alembic/versions/021_merge_idp_scim_ldap_heads.py` is `pass`, and
  `backend/alembic/versions/031_orm_name_index_alignment.py` does not recreate the constraint it
  replaced. The only downgrade exercise in this repository is a disposable-database
  check in `scripts/functional_ephemeral_runners.py` (to
  `023_model_is_public`). Do not treat `alembic downgrade` as a production
  rollback.
- To go back, stop `api` and `frontend`, restore the pre-upgrade database dump
  and, if content was written since, the matching bucket copy (see Restore),
  then start the previous image tag. Anything created after the backup is
  lost with it.
- `backend/scripts/check_schema_after_migrations.py` refuses to start the API if
  `alembic_version` says head but the tables do not match, which happens when a
  volume was created by an older `create_all` rather than migrations. Its own
  header gives the fix for a disposable stack: `docker compose down -v` then
  `docker compose up --build`. That deletes the data, so it is for demos only.
