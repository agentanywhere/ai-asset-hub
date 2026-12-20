# Docker and Compose

Five Compose files sit at the repository root. They look similar and they are
not interchangeable. This page explains what each one is for, which ports and
volumes it takes, what it expects in the environment, and what changes when you
put one of them in front of real users.

| file | project name | purpose | host ports |
|---|---|---|---|
| `docker-compose.yml` | directory name | development and the seeded demo | 9000, 9001, 9010, 9432 |
| `docker-compose.test.yml` | `aihub-test` | isolated functional-test stack | 19000, 19001, 19010, 19432, 19379, 18080, 11000, and profile ports |
| `docker-compose.cov.yml` | `aihub-cov` | dependencies only, for coverage runs | 19532, 19110, 16380, 10000 |
| `docker-compose.prod.yml` | yours | deployment from images you build and publish | 9000, 9001 |
| `docker-compose.lite.yml` | `aihub-lite` | development and evaluation with no object store (filesystem storage backend) | 9000, 9001, 9432 (the same as `docker-compose.yml`) |

The port ranges are deliberately disjoint, apart from the lite file, which
replaces the development stack rather than running beside it. You can run the development stack,
the test stack and a coverage run on one machine at the same time without any
of them noticing the others. Please do not renumber them casually; the ranges
are what makes that true.

## Contents

- [`docker-compose.yml`, development and demo](#docker-composeyml-development-and-demo)
- [`docker-compose.test.yml`, the functional stack](#docker-composetestyml-the-functional-stack)
- [`docker-compose.cov.yml`, coverage dependencies](#docker-composecovyml-coverage-dependencies)
- [`docker-compose.prod.yml`, production](#docker-composeprodyml-production)
- [`docker-compose.lite.yml`, no object store](#docker-composeliteyml-no-object-store)
- [Building images by hand](#building-images-by-hand)
- [When something will not start](#when-something-will-not-start)

## `docker-compose.yml`, development and demo

Five services: `db` (Postgres 16), `seaweedfs`, `redis`, `api` and `frontend`. Both
application images are built from source in this repository.

```sh
make demo     # SEED_DEMO=true EDITION=community docker compose up -d --build
make up       # start without forcing a rebuild or a seed
make down     # stop
make build    # build images only
```

| service | in-container | published | notes |
|---|---|---|---|
| `frontend` | 3000 | **9000** | Next.js UI |
| `api` | 8000 | **9001** | FastAPI; docs at `/api/docs`, health at `/api/health` |
| `seaweedfs` | 9000 | **9010** | S3-compatible object storage (SeaweedFS S3 gateway) |
| `db` | 5432 | **9432** | 9432 rather than 5432 so it does not collide with a local Postgres |
| `redis` | 6379 | not published | rate limiting and the optional queue |

Two named volumes, `pgdata` and `seaweedfsdata`, survive `docker compose down`.
They do not survive `docker compose down -v`, which is the command to reach for
when the schema has drifted or the object store holds data from an older
stack, and the command never to run against anything you care about.

The API waits for `db`, `redis` and `seaweedfs` to report healthy before it
starts (the object store is healthy once both its S3 gateway and its filer
answer `/healthz`), and has
its own healthcheck against `/api/health` with a 40 second grace period. The
frontend only waits for the API container to exist, not to be healthy, so on a
cold start the UI can be up a few seconds before it has anything to talk to.

### Environment

The development compose hard-codes working values so a clone boots with no
setup. Copy `.env.example` to `.env` to override any of them.

The values that matter:

- `ALLOW_INSECURE_DEFAULTS=true`. Without this the startup guard in
  `backend/app/core/startup_checks.py` refuses to boot with shipped credentials such as
  `minioadmin` and `admin-change-me`. This is the one environment where setting
  it is acceptable.
- `SEED_DEMO=true` seeds a demo catalogue on first boot.
- `ADMIN_EMAIL` and `ADMIN_PASSWORD` bootstrap the admin account **only when no
  user with that email exists**. After first boot, changing `ADMIN_PASSWORD` does nothing
  unless you also set `ADMIN_PASSWORD_RESET=true` for exactly one restart.
- `DEMO_MODE=true` provisions a viewer account and publishes its password on
  `GET /api/v1/edition` to unauthenticated callers, as long as `API_PUBLIC_URL`
  and `FRONTEND_BASE_URL` are loopback addresses. Fine for a laptop, and the
  reason the production default is false.
- `API_PUBLIC_URL=http://localhost:9001` and
  `FRONTEND_BASE_URL=http://localhost:9000` must be what a *browser* uses, not
  the internal service names, because OIDC redirect URIs and emailed links are
  built from them.
- `NEXT_PUBLIC_API_URL=http://api:8000` is the opposite case: Next.js rewrites
  run server-side inside the network, so this one is the service name.

`APP_VERSION` is the product version. It is a build argument on the API image
and surfaces at `GET /api/v1/edition`. It is not the `version` field in
`frontend/package.json`, which is a package number and means nothing here.

### Running the backend outside Docker

Bring up only the dependencies and point a local interpreter at them:

```sh
make up-db
export DATABASE_URL=postgresql+asyncpg://aihub:aihub@localhost:9432/aihub
cd backend && alembic upgrade head
```

Always run migrations rather than relying on `create_all`. `create_all` omits
CHECK constraints and leaves `alembic_version` empty, which breaks the
content-block integrity tests and any later migration round-trip.

## `docker-compose.test.yml`, the functional stack

This is the stack the functional catalogue and the browser suite run against.
It is never part of a deployment. Drive it through `scripts/test_stack.sh`
rather than `docker compose` directly, because the script sets the environment
each profile needs before it calls compose.

```sh
AHUB_TEST_EDITION=community ./scripts/test_stack.sh up core mail metrics
./scripts/test_stack.sh wait core mail metrics
./scripts/test_stack.sh logs api
./scripts/test_stack.sh down          # also removes volumes
```

Five profiles, and `core` is always included whether you ask for it or not:

| profile | services | published ports |
|---|---|---|
| `core` | `db`, `seaweedfs`, `azurite`, `redis`, `webhook`, `api`, `frontend` | 19432, 19010, 11000, 19379, 18080, 19001, 19000 |
| `idp` | Keycloak with a seeded realm | 19180 |
| `mail` | MailHog, SMTP plus an HTTP API for asserting reset tokens | 11025, 18025 |
| `mlflow` | MLflow tracking server | 15000 |
| `metrics` | a probe container; also switches Prometheus metrics on | none |

`AHUB_TEST_EDITION` defaults to `enterprise`. Set it to `community` for a
Community run; the script then also sets `AHUB_TEST_TENANT_ISOLATION=off`.
`./scripts/test_stack.sh wait` polls each service's real health endpoint with a
300 second timeout (`AHUB_TEST_WAIT_TIMEOUT`) and prints the last eighty log
lines of whatever failed to come up.

Two things in this file are deliberately fixed rather than random.
`ALLOW_INSECURE_DEFAULTS` is `"false"`, so the test stack exercises the same
startup guard a production deployment does. And the Ed25519 signing key is a
committed deterministic fixture with `HUB_SIGNING_KID=aihub-test-2026`, which
the Hub publishes as `hub-aihub-test-2026`. That is what makes
`--expected-kid hub-aihub-test-2026` a meaningful assertion in CI. It is a test
fixture, it is not secret, and it must never appear in a deployment.

Three volumes, all removed on `down`: `aihub_test_pgdata`,
`aihub_test_seaweedfsdata`, `aihub_test_mlflow`.

## `docker-compose.cov.yml`, coverage dependencies

No application containers at all: Postgres, SeaweedFS, Azurite and Redis, on their
own ports, under the project name `aihub-cov`. The backend test suite runs on
the host against them.

```sh
./scripts/run_combined_coverage.sh up       # start dependencies
./scripts/run_combined_coverage.sh measure  # unit + integration + combine
./scripts/run_combined_coverage.sh gate     # measure, then enforce the floors
./scripts/run_combined_coverage.sh down
```

`measure` and `gate` tear down and recreate the volumes first, every time. That
is not caution for its own sake: a reused database skips first-boot and seed
code paths, and the combined figure moved by nearly half a point between runs
before the wipe was made unconditional.

Every host port is overridable, so several CI matrix legs can share one agent:
`COV_PROJECT`, `COV_DB_PORT` (19532), `COV_MINIO_PORT` (19110),
`COV_REDIS_PORT` (16380), `COV_AZURITE_PORT` (10000). Azurite is the one that
tends to collide, because 10000 is a popular default; `up` passes
`--remove-orphans` specifically so a stray container from an earlier compose
file cannot keep holding that port.

## `docker-compose.prod.yml`, production

Same five services, with three differences that matter: every service has
`restart: always`, the application services carry an explicit `image:` name so
they can be pulled rather than built, and nothing is allowed to fall back to a
development default.

No images are published yet; build locally as shown. Build both images from
the build blocks in this file, tag them for a registry you control, and push.
Substitute your own registry; the registry and repository values in the Helm
chart are placeholders, not a place these images are waiting.

The compose `image:` lines interpolate four required variables. They match
the Helm split of registry, repository and tag, under the existing `AIHUB_`
prefix. There is no default. If any is unset, compose fails with a named
message rather than building a nonsense reference.

```yaml
image: ${AIHUB_IMAGE_REGISTRY:?…}/${AIHUB_IMAGE_REPOSITORY_API:?…}:${AIHUB_IMAGE_TAG:?…}
image: ${AIHUB_IMAGE_REGISTRY:?…}/${AIHUB_IMAGE_REPOSITORY_FRONTEND:?…}:${AIHUB_IMAGE_TAG:?…}
```

On a machine that can build, copy the production example, set secrets, then
build, tag and push. The `image:` names are the tags compose will push:

```sh
cp docker-compose.prod.env.example .env
chmod 600 .env
$EDITOR .env
./scripts/validate-prod-compose-env.sh
export AIHUB_IMAGE_REGISTRY=registry.example.com
export AIHUB_IMAGE_REPOSITORY_API=your-namespace/ai-asset-hub-api
export AIHUB_IMAGE_REPOSITORY_FRONTEND=your-namespace/ai-asset-hub-frontend
export AIHUB_IMAGE_TAG=replace-with-the-tag-you-pushed
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml push
```

On the deploy host, the same four variables (or the same lines in `.env`)
and the compose file are enough to pull and start:

```sh
cp docker-compose.prod.env.example .env
chmod 600 .env
$EDITOR .env
./scripts/validate-prod-compose-env.sh
export AIHUB_IMAGE_REGISTRY=registry.example.com
export AIHUB_IMAGE_REPOSITORY_API=your-namespace/ai-asset-hub-api
export AIHUB_IMAGE_REPOSITORY_FRONTEND=your-namespace/ai-asset-hub-frontend
export AIHUB_IMAGE_TAG=replace-with-the-tag-you-pushed
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

If the deploy host cannot reach a public registry at all,
`scripts/build_airgap_bundle.sh` builds the same compose file, saves every
resolved image to a tarball, and writes a short README for loading it
offline. Pass the tag as the first argument and export the same registry
and repository variables first.

### Tags and pinning

Pin everything, and pin it explicitly.

`AIHUB_IMAGE_TAG` pins both application images. It has no default. Set it
per deployment to the tag you actually pushed. Never use `latest`: a
deployment you cannot name is a deployment you cannot roll back.

The infrastructure image choices are explicit, but not all are immutable. Postgres is
`postgres:16-bookworm`, Debian-based rather than Alpine so `initdb` has working
locales. The object store is SeaweedFS, `chrislusf/seaweedfs:4.48`, in the
four Compose files that run an object store and in the Helm chart: the Apache-2.0 image the SeaweedFS
project publishes on Docker Hub, pulled anonymously. It runs as one
`weed server -filer -s3` process (master, volume server, filer and S3 gateway)
with the S3 API on port 9000, so `MINIO_ENDPOINT` keeps its port. Its licence
and source are recorded in `NOTICE`. The Hub talks to it only over the S3 HTTP
API; if you would rather run something else, point `MINIO_ENDPOINT` at any
other S3-compatible store. Until October 2026 the files ran a community build
of the MinIO server instead; SeaweedFS cannot read a MinIO data volume, so see
[moving content from MinIO](BACKUP-AND-UPGRADE.md#moving-content-from-the-bundled-minio-to-seaweedfs)
before upgrading a stack that holds content. Redis is pinned
to `redis:7.2.10-alpine`, a BSD-licensed 7.2 release used by this version;
see the licence note in `NOTICE` before moving it.

### Environment

`docker-compose.prod.env.example` is reconciled against the `environment:`
block of the production compose and annotates every variable as required or
optional. The ones with sharp edges:

- **`SECRET_KEY`** is required. Startup refuses shipped defaults, and refuses
  any checked secret beginning `CHANGE_ME`, whenever `DEBUG=false` and
  `ALLOW_INSECURE_DEFAULTS` is not set.
- **`POSTGRES_USER`** must be a plain identifier: letters, digits and
  underscore only. A quote, a dollar sign or a backslash makes initialisation
  fail at `CREATE EXTENSION plpgsql`, which is a confusing way to learn about a
  password policy.
- **`POSTGRES_PASSWORD`** is applied by the Postgres image **only when
  initialising an empty data directory**. Changing it against a populated
  volume does not rotate anything; it just stops the new configuration from
  connecting.
- **`MINIO_ROOT_USER`** and **`MINIO_ROOT_PASSWORD`** (historical names) are
  the object store's S3 access key and secret. SeaweedFS reads them on every
  start (as `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`), so changing them
  and recreating both `seaweedfs` and `api` rotates the credential. Never
  leave them empty: a SeaweedFS S3 gateway with no identity configured accepts
  anonymous requests.
- **`API_PUBLIC_URL`**, **`FRONTEND_BASE_URL`**, **`NEXT_PUBLIC_API_URL`** and
  **`CORS_ORIGINS`** must all be the URLs a browser really uses. A localhost
  value here sends users password-reset links that cannot work. `CORS_ORIGINS`
  must be explicit origins; a wildcard is refused when credentials are enabled.
- **`EDITION`** is `community` or `enterprise`. `enterprise` only attempts to
  activate an installed, valid Commercial plugin; without one, the public
  stubs still return HTTP 403.
- **`DEMO_MODE`** should be `false`. When true on a deployment whose public URLs
  are loopback addresses, the demo password is served in clear text to
  unauthenticated callers on `GET /api/v1/edition`; on any other deployment the
  API refuses to publish it and logs a warning.
- **`ALLOW_INSECURE_DEFAULTS`** must stay false. There is no production reason
  to set it.
- **`HUB_SIGNING_KEY_B64URL`**, **`HUB_PUBLIC_KEY_B64URL`** and
  **`HUB_SIGNING_KID`** configure the custody signing identity. If you leave
  them unset the API generates a key on first boot and persists it to
  `/app/.aihub` on the `hubsigning` volume, publishing it under a `hub-dev-`
  identifier that `scripts/assert_hub_keys.py` refuses. Set them, and back up
  the private half before first use: lose it and every receipt you have issued
  becomes unverifiable.

Production adds a third volume, `hubsigning`, mounted at `/app/.aihub`, so a
generated key survives a redeploy. It is not a substitute for configuring one.

### Generating a custody signing key

Ed25519, DER, base64url without padding. This exact procedure is exercised
against the application's own key loader by
`backend/tests/unit/test_signing.py`, so it is not guesswork.

```sh
openssl genpkey -algorithm ED25519 -out hub_signing_private.pem

B64URL="import base64,sys; print(base64.urlsafe_b64encode(sys.stdin.buffer.read()).rstrip(b'=').decode())"

HUB_SIGNING_KEY_B64URL=$(openssl pkey -in hub_signing_private.pem -outform DER | python3 -c "$B64URL")
HUB_PUBLIC_KEY_B64URL=$(openssl pkey -in hub_signing_private.pem -pubout -outform DER | python3 -c "$B64URL")
```

Set both, along with a `HUB_SIGNING_KID` that means something to you, for
example `prod-2026`. The API publishes it as `hub-prod-2026`. Then confirm what
the deployment actually serves:

```sh
python scripts/assert_hub_keys.py \
  --url https://hub.example.com/.well-known/hub-keys \
  --expected-kid hub-prod-2026
```

Store `hub_signing_private.pem` wherever you keep secrets, and back it up
before the first upload. Losing the private half does not just stop new
signing; it makes every receipt you have already issued unverifiable.

Rotation needs care, and the current implementation makes that stark: the key
document publishes exactly one key (`backend/app/core/signing.py` builds a one-entry
`keys` list). There is no overlap window. The moment you rotate, any receipt
signed under the old identifier can no longer be verified from
`/.well-known/hub-keys`, because the key it names is no longer there. Until
multi-key publication exists, treat rotation as a deliberate operation:
archive the old public key where your consumers can reach it, and tell them
before you rotate rather than after.

### What this file does not do

It publishes plain HTTP on 9000 and 9001. TLS termination, a reverse proxy,
network policy, backups and secret storage are all yours. Put something in
front of it.

## `docker-compose.lite.yml`, no object store

Four services: `db`, `redis`, `api` and `frontend`, with the development
defaults of `docker-compose.yml`. There is no `seaweedfs`: the API runs the
filesystem storage backend (`DEFAULT_STORAGE_BACKEND=filesystem`,
`FILESYSTEM_ROOT=/app/data/objects`) on the named volume `hubobjects`. The
volumes are `pgdata` and `hubobjects` under the project `aihub-lite`, so they
never mix with the default stack's. The API healthcheck calls
`/api/health/ready`, which probes the store.

```sh
docker compose -f docker-compose.lite.yml up -d --build
docker compose -f docker-compose.lite.yml down        # keep the volumes
docker compose -f docker-compose.lite.yml down -v     # delete content and catalogue
```

Single machine, one API replica, not for production. See
[Run without an object store](how-to/run-without-an-object-store.md).

## Building images by hand

For a registry you control, use the production flow above. Compose names,
builds and pushes both images from `docker-compose.prod.yml`. The commands
below are only for a local tag that never leaves the machine.

```sh
docker build -t ai-asset-hub-api:local --build-arg APP_VERSION=0.7.3 backend
docker build -t ai-asset-hub-frontend:local \
  --build-arg NEXT_PUBLIC_API_URL=https://hub.example.com frontend
```

`NEXT_PUBLIC_API_URL` is baked into the frontend at build time for
server-side rendering, so an image built for one origin will not work at
another. Rebuild rather than re-tag.

The public CI workflow also builds the frontend image on every run, which is
how a Next.js static-configuration regression gets caught before it reaches a
deployment.

For every environment variable, see [CONFIGURATION.md](CONFIGURATION.md). For backups, restores and upgrades, see [BACKUP-AND-UPGRADE.md](BACKUP-AND-UPGRADE.md).

## When something will not start

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md). The first three commands
are almost always `docker compose ps`, `docker compose logs api` and checking
that nothing else already owns the port.
