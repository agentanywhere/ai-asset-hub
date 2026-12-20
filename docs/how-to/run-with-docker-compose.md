# Run with Docker Compose

**Goal:** start the Hub with the right Compose file: `docker-compose.yml` for
development and evaluation, or `docker-compose.prod.yml` for a deployment that
holds real data.

**Prerequisites:** Docker with Compose v2 and about 6 GB of memory for Docker.
For production you also need a container registry you can push to, because no
images are published for this project.

The two files differ in ways that matter:

| | `docker-compose.yml` (development) | `docker-compose.prod.yml` (production) |
|---|---|---|
| images | built from source on `up --build` | named by `AIHUB_IMAGE_*` variables; build, push, then pull |
| credentials | inline development defaults, `ALLOW_INSECURE_DEFAULTS=true` | none; you set every secret, and the startup guard refuses defaults |
| demo data | `SEED_DEMO` and `DEMO_MODE` default to `true` | both default to `false` |
| signing key | generated inside the container, lost when it is recreated | from `HUB_SIGNING_*`, or generated onto the `hubsigning` volume |
| published ports | 9000, 9001, 9010 (S3 API, SeaweedFS), 9432 (Postgres) | 9000, 9001 |
| restart policy | none | `restart: always` |

Every detail of both files, and of the test and coverage files, is in
[Docker and Compose](../DOCKER.md).

## Contents

- [Development and evaluation](#development-and-evaluation)
- [Production](#production)
- [Related](#related)

## Development and evaluation

1. Start the stack. Either command works from the repository root:

   ```sh
   make demo        # SEED_DEMO=true EDITION=community docker compose up -d --build
   make up          # docker compose up -d, without forcing a rebuild
   ```

2. Optional: override defaults. Copy the example file and edit it; the
   development Compose file reads `.env` from the repository root.

   ```sh
   cp .env.example .env
   ```

   Only the variables named in the `api` service's `environment:` block reach
   the API. To pass another one, such as `OPENAI_API_KEY`, add it to that block.

3. Stop it with `make down`. Your data stays in the `pgdata` and `seaweedfsdata`
   volumes. `docker compose down -v` deletes them.

**Check that it worked.**

```sh
curl -s http://localhost:9001/api/health/ready
curl -s http://localhost:9001/api/v1/edition | python3 -m json.tool
```

The first prints `{"status":"ready","database":"ok"}`. The second reports
`"edition": "community"` and `"version": "dev"`, because development builds
use the default `APP_VERSION` of `dev` unless you set it.

**If it did not work,** see [Troubleshooting](../TROUBLESHOOTING.md#bringing-the-stack-up).
The usual causes are a port already in use, too little memory for Docker, or a
volume left over from an older schema.

## Production

1. On a machine that can build, create the production environment file and
   fill in every value marked required:

   ```sh
   cp docker-compose.prod.env.example .env
   chmod 600 .env
   ```

   At minimum: `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`,
   `POSTGRES_PASSWORD`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`,
   `API_PUBLIC_URL`, `FRONTEND_BASE_URL`, `NEXT_PUBLIC_API_URL`,
   `CORS_ORIGINS`, and the three `HUB_SIGNING_*` values
   ([how to generate them](sign-and-verify-custody-receipts.md#1-generate-a-signing-key)).
   The example file sets `EDITION=enterprise`; set `EDITION=community` for this
   repository.

2. Check the file:

   ```sh
   ./scripts/validate-prod-compose-env.sh
   ```

   It checks that `POSTGRES_USER` is a plain identifier and that no
   unsubstituted `$(NAME)` placeholders remain in the rows it knows.

3. Name the images, then build and push them. `AIHUB_IMAGE_TAG` has no
   default; never use `latest`.

   ```sh
   export AIHUB_IMAGE_REGISTRY=registry.example.com
   export AIHUB_IMAGE_REPOSITORY_API=your-namespace/ai-asset-hub-api
   export AIHUB_IMAGE_REPOSITORY_FRONTEND=your-namespace/ai-asset-hub-frontend
   export AIHUB_IMAGE_TAG=0.7.3-1
   export APP_VERSION=0.7.3
   docker compose -f docker-compose.prod.yml build
   docker compose -f docker-compose.prod.yml push
   ```

   `NEXT_PUBLIC_API_URL` is baked into the frontend image at build time, so
   build it with the value the deployment will use.

4. On the deploy host, with the same `.env` and the same four `AIHUB_IMAGE_*`
   variables, pull and start:

   ```sh
   docker compose -f docker-compose.prod.yml pull
   docker compose -f docker-compose.prod.yml up -d
   ```

   The API image runs `alembic upgrade head` and a schema check on every start,
   before it serves.

5. Put TLS in front of ports 9000 and 9001. The production file publishes plain
   HTTP. See [Put the Hub behind TLS and a reverse proxy](put-behind-a-reverse-proxy.md).

**Check that it worked.**

```sh
curl -s https://hub.example.com/api/v1/edition | python3 -m json.tool
python3 scripts/assert_hub_keys.py \
  --url https://hub.example.com/.well-known/hub-keys \
  --expected-kid hub-prod-2026
```

The edition response shows `"edition": "community"` and the `version` you
built. The key assertion passes only when the deployment publishes the
identifier you configured; replace `hub-prod-2026` with `hub-` followed by your
`HUB_SIGNING_KID`.

**If it did not work:**

- The API container exits and its log names variables after `Refusing to start
  with insecure or incomplete configuration`: set real values for every name
  listed. See [Troubleshooting](../TROUBLESHOOTING.md#the-api-refuses-to-start-on-configuration).
- Compose stops with `Set AIHUB_IMAGE_REGISTRY …`: export the four image
  variables in the shell that runs `docker compose`, for every command,
  including `exec` and `logs`.
- An air-gapped host: `scripts/build_airgap_bundle.sh` saves the resolved images
  to a tarball. See [Docker and Compose](../DOCKER.md#docker-composeprodyml-production).

## Related

- [Back up, restore and upgrade](../BACKUP-AND-UPGRADE.md)
- [Configuration](../CONFIGURATION.md) for every variable
- [Deploy with Helm](deploy-with-helm.md) for Kubernetes
