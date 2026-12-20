# Changelog

All notable changes are documented here.

The running product version is `APP_VERSION` on the API image
(`GET /api/v1/edition`). The `VERSION` file at the repository root records the
release line. Nothing in this tree reads that file yet.

## Unreleased

Custody:

- Fetching an `http(s)` address into custody no longer fails with HTTP 502
  `custody.retrieval_failed` ("Download incomplete") when the source server
  compresses its responses. The Hub asks for the file uncompressed, so the size,
  the SHA-256 and the signature are of the file itself, and refuses a server that
  compresses anyway with an error that says so. A retry that finds a complete or
  oversized partial download starts again instead of failing with HTTP 416.
- A resumed custody download can no longer join bytes of two different files and
  sign the result. This could happen when a download broke off and the same
  version was retried with another address, or after the file at the source had
  changed. The Hub now resumes only from the same address, when the source
  confirms with a strong `ETag` or a `Last-Modified` date that the file is
  unchanged. Otherwise it starts again, also for partial downloads left by
  earlier versions.

Storage:

- New opt-in `filesystem` storage backend (the backend is tested in CI; `docker-compose.lite.yml` and the how-to commands have not yet been run end to end). With `DEFAULT_STORAGE_BACKEND=filesystem`
  and `FILESYSTEM_ROOT`, uploaded content lives in a directory on a volume and
  no object-store container is needed (development, evaluation, single node).
  Writes are atomic (temporary file, `fsync`, rename, directory `fsync`); keys
  are encoded so none can escape the root or collide, even on a
  case-insensitive volume; symbolic links inside the store are refused;
  files are mode 0600. `FILESYSTEM_MIN_FREE_BYTES` (default 512 MiB) keeps a
  free-space reserve and `FILESYSTEM_TEMP_MAX_AGE_SECONDS` (default 24 hours)
  ages out temporary files left by a crash. Presigned URLs for this backend
  are served by the API (`GET`/`PUT /api/v1/storage/filesystem/object`,
  HMAC-signed with a key derived from `SECRET_KEY`, bound to method, key and
  expiry). A `kms_key_reference` and per-version bucket or region placement
  are refused on this backend. Design and limits:
  docs/explanation/filesystem-backend.md; setup:
  docs/how-to/run-without-an-object-store.md.
- `docker-compose.lite.yml`: Postgres, Redis, API and UI with the filesystem
  backend on the `hubobjects` volume and no SeaweedFS. The default Compose
  files are unchanged. The API image now contains an empty
  `/app/data/objects` owned by uid 10001.
- Helm: `filesystemStorage.*` values add a kept ReadWriteOnce claim for the
  store, set the backend, use the `Recreate` strategy and the
  `/api/health/ready` probe, and refuse more than one API replica. Defaults
  are unchanged.
- With the filesystem backend selected, `GET /api/health/ready` also probes
  the store (HTTP 503 `storage_unavailable` when it fails) and the unused
  `MINIO_*` defaults are no longer reported as insecure defaults. Two new
  error codes apply to every backend's callers: HTTP 400 `storage.invalid_key`
  and HTTP 507 `storage.insufficient_space`, raised only by the filesystem
  backend today. Nothing changes for S3 or Azure deployments.

Deployment:

- The Compose files pass `TRUSTED_PROXIES` to the API, so setting it in `.env`
  now takes effect. It still defaults to empty. Before this, a Compose
  deployment behind a proxy had to edit the file, or every user shared one
  login rate limit.

Object store:

- The Compose files and the Helm chart bundle SeaweedFS
  (`chrislusf/seaweedfs:4.48`, Apache-2.0) instead of the community MinIO
  build, as a single `weed server -filer -s3` process with S3 on port 9000.
  No application setting changes: `MINIO_*` still configure the API, and
  `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` (Compose) and `minio.rootUser` /
  `minio.rootPassword` (Helm) become the store's S3 access key and secret.
  The service, volume and Helm resources are renamed (`seaweedfs`,
  `seaweedfsdata`, `<release>-seaweedfs`). SeaweedFS cannot read a MinIO
  volume: copy existing content across before upgrading, as described in
  docs/BACKUP-AND-UPGRADE.md. The API now waits for the store to be healthy.

Security:

- Password change and password reset now revoke every access token issued to
  the account before the change (a per-user cutoff in the Redis revocation
  store, compared with a new millisecond `iat_ms` claim). Change-password
  returns a fresh `access_token` and re-sets the browser cookie, so only the
  session that made the change continues. If Redis cannot record the
  revocation the request fails with HTTP 503 and the password is not changed.
  API keys are not affected.
- `X-Forwarded-For` is ignored unless the connecting address is listed in the
  new `TRUSTED_PROXIES` setting (IPs or CIDRs). The header is then read from
  the right. Previously the first entry was believed from any client, so the
  per-IP login and password-reset limits could be dodged. Behind a proxy, set
  `TRUSTED_PROXIES`, or every client counts as the proxy's address.

Helm chart 0.4.0:

- No insecure defaults: `minio.rootUser`, `minio.rootPassword` and
  `postgresql.auth.password` are required, `minioadmin` and wildcard CORS are
  refused at render time, and `api.env.corsOrigins` defaults to
  `secrets.frontendBaseUrl`. `deploy/helm/ai-asset-hub/values.example.yaml` and a documented install.
- Custody signing key: `signing.existingSecret` or inline
  `signing.privateKeyB64url`/`publicKeyB64url`/`kid`, wired to
  `HUB_SIGNING_KEY_B64URL`, `HUB_PUBLIC_KEY_B64URL` and `HUB_SIGNING_KID`.
  Without one, a kept PersistentVolumeClaim holds the generated key and the
  chart refuses more than one API replica.
- External S3 (`minio.enabled: false` with `s3.*`), external Redis
  (`redis.url`), and `api.env.trustedProxies`.
- `frontend.nextPublicApiUrl` now sets `NEXT_PUBLIC_API_URL` (default: the
  in-cluster API Service); `frontend.publicApiUrl` is removed. Previously the
  frontend pod pointed at `secrets.apiPublicUrl`, `http://localhost:9001` by
  default.

Python SDK 0.6.0:

- `presign_*_download` calls `GET content/download-url`, and
  `download_*_content` (and `ahub ... content-download`) streams
  `GET content/download` through the Hub; 0.5.0 called a `POST
  presign-download` route that does not exist.
- `detach_model_content` calls `DELETE content` and returns `None`.
- `presign_model_upload` sends `filename` and `replace`; new
  `commit_model_upload`.
- `ahub ... version-lifecycle --status` takes `published`, `deprecated` or
  `retired`, the states the API accepts.
- New `create_module_version`, `set_module_version_lifecycle` and
  `delete_module_version`, so `ahub module version-create`,
  `version-lifecycle` and `version-delete` work.
- A backend test checks every route the SDK calls against the API's OpenAPI
  schema.

Documentation:

- `docs/EDITIONS.md` no longer lists audit forwarding as a Community feature:
  Community's SIEM hook does nothing without the Commercial package.
- New `docs/testing-playwright.md`, referenced by the visual-regression spec.
- Reorganise the documentation into tutorials, how-to guides, reference and
  explanation, with a map at `docs/README.md`, and correct statements that did
  not match the code (role permissions, presign response fields, audit
  transaction behaviour, admin bootstrap, Helm and SDK behaviour).
- Add `scripts/check_docs.py`, run in CI, which checks links, anchors, the
  documentation map, SDK calls in examples, and the configuration, Makefile and
  Helm references against the code.

## 0.7.3

Current Community tree.

- Record the release line in `VERSION` (`0.7.3`).
- Make the production image registry and tag operator-supplied.
- Fail documented setup commands and script-to-script references when the
  named file is missing.
- Drop the pass-through attestation field the Hub never minted or verified.
- Describe custody key discovery and signing in this product's own terms.

## 0.7.0

Heading retained because the Commercial installer used to look for it. It
described the original Community extraction, not a tagged 0.7.0 of this tree.
This repository has never published a 0.7.0 tag.

- Establish the standalone AI Asset Hub Community repository.
- Preserve Community route seams, custody verification and audit coverage.
- Add independent build, test, functional, browser and custody gates.
- Publish Apache-2.0 governance and consumer integration guidance.
