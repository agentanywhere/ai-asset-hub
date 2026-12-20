# Configuration reference

Environment variables read by the API (the `Settings` class in `backend/app/core/config.py`, plus the few values read directly from the environment), by the Compose files and by the frontend build. Variables are matched case-insensitively by the Settings class; the upper-case form is used here.

Sources: `backend/app/core/config.py`, `backend/app/core/startup_checks.py`, `backend/app/core/signing.py`, `docker-compose.yml`, `docker-compose.prod.yml`, `.env.example`, `backend/.env.example` and `docker-compose.prod.env.example`. If a variable is not in this page, the code does not read it.

How to read the table:

- **Default** is the value in the Settings class unless the cell says a compose file differs. Defaults in the compose files are inline and need no `.env`.
- **Required for production** means a production deployment must set it (to a non-default value where the default is insecure) for the API to start or to work correctly. `no` means optional. Empty and unsubstituted `$(NAME)` values are treated as unset.
- Where a variable is given in `.env`, `docker-compose.yml` passes only the ones named in its `environment:` block; the others reach the API only if you add them there. `docker-compose.prod.yml` passes the ones named in its own `environment:` block. [DOCKER.md](DOCKER.md) has the compose detail.

The three example files are `.env.example` (development, copied to `.env` at the repository root), `docker-compose.prod.env.example` (production, annotated required or optional per variable and checked by `scripts/validate-prod-compose-env.sh`) and `backend/.env.example` (for running the backend outside Docker).


## Contents

- [Authentication and bootstrap administrator](#authentication-and-bootstrap-administrator)
- [Core service](#core-service)
- [Database, cache and object storage](#database-cache-and-object-storage)
- [Custody signing](#custody-signing)
- [Email, webhooks and notifications](#email-webhooks-and-notifications)
- [Observability and search](#observability-and-search)
- [Commercial-only settings](#commercial-only-settings)
- [Image selection (production compose only)](#image-selection-production-compose-only)

## Authentication and bootstrap administrator

All authentication variables in one place. Community uses local accounts: bcrypt-hashed passwords, JWT bearer tokens and `ahub_` API keys. OIDC, SAML and SCIM single sign-on are Commercial; their variables are in [Commercial-only settings](#commercial-only-settings). At startup, outside `DEBUG`, `TESTING` and `ALLOW_INSECURE_DEFAULTS`, the API refuses to boot if `SECRET_KEY`, `ADMIN_PASSWORD`, `MINIO_ACCESS_KEY` or `MINIO_SECRET_KEY` still hold their shipped values or begin with `CHANGE_ME`, if `CORS_ORIGINS` contains `*`, or if `DEMO_MODE` is on without a demo email and password (`backend/app/core/startup_checks.py`).

| name | default | meaning | required for production |
|---|---|---|---|
| `SECRET_KEY` | `change-me-in-production-use-env-SECRET_KEY` (refused at startup) | Key used to sign JWT access tokens. Use a long random value. | yes |
| `ALGORITHM` | `HS256` | JWT signing algorithm. | no |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Lifetime of an access token. | no |
| `API_KEY_PREFIX` | `ahub_` | Prefix of generated API keys. | no |
| `BCRYPT_ROUNDS` | `12` | Work factor for password hashing. | no |
| `ADMIN_EMAIL` | `admin@localhost` | Bootstrap administrator address. At every start, an admin account with this email is created if no user has it. | yes |
| `ADMIN_PASSWORD` | `admin-change-me` (refused at startup) | Bootstrap administrator password. Used only to create the admin; later changes to this variable do not change a live password unless `ADMIN_PASSWORD_RESET` is set. | yes |
| `ADMIN_PASSWORD_RESET` | `false` | One-shot: when `true`, resets the existing admin password from `ADMIN_PASSWORD` at boot and logs a warning. Set it back to `false` afterwards. | no |
| `DEMO_MODE` | `false` (the development compose file sets `true`) | When `true`, provisions a viewer demo user and publishes its credentials, unauthenticated, on `GET /api/v1/edition`, but only while `API_PUBLIC_URL` and `FRONTEND_BASE_URL` are loopback addresses. Requires `DEMO_EMAIL` and `DEMO_PASSWORD`; the email must differ from `ADMIN_EMAIL`. When `false`, the account at `DEMO_EMAIL` is deactivated at startup. Leave off in production. | no |
| `DEMO_EMAIL` | unset (development compose: `demo@localhost`) | Demo user address. Required when `DEMO_MODE=true`. | no |
| `DEMO_PASSWORD` | unset (development compose: `demo-change-me`) | Demo user password. Required when `DEMO_MODE=true`. | no |
| `ALLOW_INSECURE_DEFAULTS` | `false` (the development compose file sets `true`) | Lets the API start with shipped insecure defaults, logging a warning. Never set in production. | no |
| `PASSWORD_RESET_TOKEN_TTL_MINUTES` | `60` | Lifetime of a password-reset token. | no |
| `PASSWORD_RESET_RETURN_LINK_DEBUG` | `false` | When `true`, the forgot-password response includes the reset URL. Local development only. | no |
| `RATE_LIMIT_LOGIN_PER_ACCOUNT` | `5` | Login attempts per minute per account. | no |
| `RATE_LIMIT_LOGIN_PER_IP` | `20` | Login attempts per minute per client IP. | no |
| `RATE_LIMIT_FORGOT_PER_ACCOUNT` | `3` | Forgot-password requests per hour per account. | no |
| `RATE_LIMIT_FORGOT_PER_IP` | `10` | Forgot-password requests per hour per client IP. | no |
| `RATE_LIMIT_RESET_PER_IP` | `5` | Password-reset submissions per hour per client IP. | no |
| `RATE_LIMIT_CHANGE_PASSWORD_PER_USER` | `10` | Change-password requests per hour per user. | no |
| `RATE_LIMIT_AUTHENTICATED_PER_PRINCIPAL` | `600` | Authenticated requests per minute per principal. | no |
| `RATE_LIMIT_SCIM_PER_TOKEN` | `120` | SCIM requests per minute per token. SCIM is a Commercial feature. | no |
| `TRUSTED_PROXIES` | empty | Comma-separated IPs or CIDRs of the reverse proxies in front of the API. Empty means `X-Forwarded-For` is ignored and the per-IP limits use the socket peer address. When the peer is listed, the header is read from the right and the first address that is not a listed proxy is the client. Also have the proxy overwrite `X-Forwarded-For` with the client address (nginx: `proxy_set_header X-Forwarded-For $remote_addr;`). | yes, behind a proxy |

## Core service

| name | default | meaning | required for production |
|---|---|---|---|
| `EDITION` | `community` | `community` or `enterprise`. Community leaves the Commercial operations answering HTTP 403. The production example file sets `enterprise`; set `community` for this repository. | yes |
| `APP_VERSION` | `dev` | Product version shown on `GET /api/v1/edition` and in OpenAPI. Normally baked in at image build by the Dockerfile `APP_VERSION` build argument. | no |
| `APP_NAME` | `Enterprise AI Hub` | Application name. Not read by Community code in this repository. | no |
| `API_V1_PREFIX` | `/api/v1` | URL prefix of the versioned API. | no |
| `DEBUG` | `false` | Enables SQL echo and permits insecure-default startup with a warning. Not for production. | no |
| `TESTING` | `false` | Test-harness mode: creates tables at boot and skips bucket creation. Not for production. | no |
| `SEED_DEMO` | `false` (development compose: `true`; production compose: `false`) | When `true`, plants the evaluation catalogue at boot. Does not delete rows already present. | no |
| `API_PUBLIC_URL` | `http://localhost:9001` | Public base URL of the API, used for external links. A non-loopback value marks the deployment as production-shaped. | yes |
| `FRONTEND_BASE_URL` | `http://localhost:9000` | Public UI origin. Password-reset email links are built from it. | yes |
| `CORS_ORIGINS` | `http://localhost:9000,http://frontend:9000` | Allowed browser origins, comma-separated or a JSON array. `*` is refused. Must include `FRONTEND_BASE_URL`. The production compose file requires it. | yes |
| `URL_GUARD_ALLOW_PRIVATE` | `false` | Allows private or Docker-network destinations for outbound webhooks and URI fetches. Needed by the isolated test stack; keep `false` in production. | no |
| `LOGIN_PRODUCT_NAME` | unset | Optional product title returned in `login_branding` on `GET /api/v1/edition`. | no |
| `LOGIN_TAGLINE` | unset | Optional tagline returned in `login_branding`. | no |
| `SSO_BUTTON_LABEL` | `Sign in with SSO` | Label of the single sign-on button in `login_branding`. | no |
| `NEXT_PUBLIC_API_URL` | `http://api:8000` in the compose files | Frontend: API URL baked into the Next.js build and used for server-side fetches. Set before building the frontend image; changing it requires a rebuild. In `docker-compose.prod.env.example`. | yes |

## Database, cache and object storage

| name | default | meaning | required for production |
|---|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://aihub:aihub@db:5432/aihub` | Async SQLAlchemy URL for Postgres. The production compose file builds it from `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB`. | yes |
| `POSTGRES_USER` | `aihub` (compose) | Compose only: Postgres role created by the `db` service. Must be a plain identifier; `scripts/validate-prod-compose-env.sh` checks it. | yes |
| `POSTGRES_PASSWORD` | `aihub` (compose default); Settings field unset | Compose: password for the `db` service, applied only when the data directory is first initialised. The API also reads it to warn about `CHANGE_ME` placeholders. | yes |
| `POSTGRES_DB` | `aihub` (compose) | Compose only: database name. | yes |
| `REDIS_URL` | `redis://redis:6379/0` | Redis for rate limiting and token revocation. Bearer-token requests are refused with HTTP 503 when it cannot be reached. | no |
| `MINIO_ENDPOINT` | `minio:9000` | S3-compatible endpoint, host and port. The supplied Compose files set `seaweedfs:9000`. The `MINIO_*` names are historical and work with any S3-compatible store. | no |
| `MINIO_ACCESS_KEY` | `minioadmin` (refused at startup) | Object-store access key. The production compose file passes `MINIO_ROOT_USER`. | yes |
| `MINIO_SECRET_KEY` | `minioadmin` (refused at startup) | Object-store secret key. The production compose file passes `MINIO_ROOT_PASSWORD`. | yes |
| `MINIO_ROOT_USER` | `minioadmin` (compose) | Compose only: S3 access key of the `seaweedfs` service (passed to it as `AWS_ACCESS_KEY_ID`). | yes |
| `MINIO_ROOT_PASSWORD` | `minioadmin` (compose) | Compose only: S3 secret key of the `seaweedfs` service (passed to it as `AWS_SECRET_ACCESS_KEY`). | yes |
| `MINIO_BUCKET` | `aihub` | Bucket name; created at boot if missing. | no |
| `MINIO_SECURE` | `false` | Use TLS to the object store. | no |
| `MINIO_SSE_KMS_ENABLED` | `false` | Use SSE-KMS on uploads when an organisation has a KMS key reference. The organisation setting is a Commercial feature. | no |
| `DEFAULT_STORAGE_BACKEND` | `s3` | `s3` (the bundled SeaweedFS or any S3-compatible store), `azure`, or `filesystem` (a local directory, single node; see [Run without an object store](how-to/run-without-an-object-store.md)). | no |
| `DEFAULT_CUSTODY_MODE` | `tiered` | Default custody mode. | no |
| `AZURE_BLOB_ACCOUNT_NAME` | unset | Azure storage account name. Used when the Azure backend is selected. | no |
| `AZURE_BLOB_CONTAINER` | unset | Azure container name. | no |
| `AZURE_BLOB_CREDENTIAL_REFERENCE` | unset | Name of an environment variable that holds the account key or connection string. Not the secret itself and not a Key Vault URI. | no |
| `AZURE_BLOB_CUSTOMER_MANAGED_KEYS_ENABLED` | `false` | Azure customer-managed-key option. | no |
| `AZURE_BLOB_ENDPOINT` | `https://<account>.blob.core.windows.net` | Read directly from the environment (not the Settings class). Blob endpoint override, needed for Azurite or private endpoints. | no |
| `FILESYSTEM_ROOT` | unset | Absolute directory that holds content when `DEFAULT_STORAGE_BACKEND=filesystem`. Created with mode 0700 if missing; a non-empty directory without the store's `aihub-store.json` marker is refused. Must be on a persistent volume. Required (and checked at startup) when the filesystem backend is selected. | with `filesystem` |
| `FILESYSTEM_MIN_FREE_BYTES` | `536870912` (512 MiB) | Free-space reserve on the filesystem store's volume. A write of known size that would leave less is refused with HTTP 507; a streamed upload stops when the volume reaches the reserve. `0` disables the reserve. | no |
| `FILESYSTEM_TEMP_MAX_AGE_SECONDS` | `86400` (24 hours) | Temporary upload files older than this are removed when the API starts (left by a crash). At least `3600`. | no |
| `CONTENT_ALLOW_FILE_URI` | `false` | Allow `file://` as an external URI scheme. Air-gapped installs only. | no |
| `CONTENT_DIRECT_UPLOAD_THRESHOLD_BYTES` | `67108864` (64 MiB) | Size at or above which clients should use presigned direct upload. Not read by Community code in this repository. | no |
| `CONTENT_PRESIGN_DOWNLOAD_TTL_SECONDS` | `900` | Lifetime of presigned download URLs (at most 604800 with the filesystem backend, as with S3). | no |
| `CONTENT_PRESIGN_UPLOAD_TTL_SECONDS` | `900` | Lifetime of presigned upload URLs. | no |
| `CONTENT_UPLOAD_PART_SIZE_BYTES` | `8388608` (8 MiB) | Multipart part size for streamed uploads. | no |
| `RETRIEVAL_WORKER_CONCURRENCY` | `1` | Parallel pulls by the URI-ingest retrieval worker. Not read by Community code in this repository. | no |
| `RETRIEVAL_WORKER_CHUNK_SIZE_BYTES` | `8388608` (8 MiB) | Chunk size of the retrieval worker. | no |
| `RETRIEVAL_WORKER_RETRY_LIMIT` | `0` | Automatic retries of the retrieval worker. Not read by Community code in this repository. | no |

## Custody signing

If none of the three key variables is set, the API generates an Ed25519 key on first boot, writes it to `HUB_SIGNING_KEY_PATH` and publishes it under a `hub-dev-` identifier. In the development compose file that path is inside the container, so recreating the container changes the key; see [QUICKSTART.md](QUICKSTART.md#8-about-the-demo-stacks-key-identifier). Key generation: [DOCKER.md](DOCKER.md#generating-a-custody-signing-key).

| name | default | meaning | required for production |
|---|---|---|---|
| `HUB_SIGNING_KEY_B64URL` | unset | Ed25519 private key, PKCS#8 DER, base64url without padding. | no |
| `HUB_PUBLIC_KEY_B64URL` | unset | Matching public key, SPKI DER, base64url without padding. | no |
| `HUB_SIGNING_KID` | unset | Short stable identifier; published as `hub-<value>`. | no |
| `HUB_SIGNING_KEY_PATH` | `.aihub/hub_signing_ed25519.pem` (production compose: `/app/.aihub/hub_signing_ed25519.pem`) | File in which a generated key is persisted. The directory must be writable by the API user or startup fails. | no |
| `COMPLIANCE_MANIFEST_HMAC_SECRET` | unset | Compliance-pack manifest HMAC secret. Not read by Community code in this repository. | no |
| `COMPLIANCE_PACK_ED25519_PRIVATE_KEY_PEM` | unset | Compliance-pack signing key, inline PEM. Not read by Community code in this repository. | no |
| `COMPLIANCE_PACK_ED25519_PRIVATE_KEY_PATH` | unset | Compliance-pack signing key file path. Not read by Community code in this repository. | no |
| `COMPLIANCE_PACK_SIGNING_KEY_ID` | unset | Key identifier for compliance-pack signatures. Not read by Community code in this repository. | no |

## Email, webhooks and notifications

| name | default | meaning | required for production |
|---|---|---|---|
| `SMTP_HOST` | unset | SMTP server for password-reset email. Without it, forgot-password succeeds but sends nothing. | no |
| `SMTP_PORT` | `587` | SMTP port. | no |
| `SMTP_USER` | unset | SMTP user. | no |
| `SMTP_PASSWORD` | unset | SMTP password. | no |
| `SMTP_STARTTLS` | `true` | Use STARTTLS. | no |
| `SMTP_USE_SSL` | `false` | Use implicit TLS. | no |
| `EMAIL_FROM` | unset | Sender address. | no |
| `MODULE_WEBHOOK_URL` | unset | URL that receives module lifecycle events. | no |
| `MODULE_WEBHOOK_SECRET` | unset | HMAC secret for the module webhook. | no |
| `EVAL_WEBHOOK_URL` | unset | URL that receives evaluation-run events. | no |
| `EVAL_WEBHOOK_SECRET` | unset | HMAC secret for the evaluation webhook. | no |
| `PRODUCT_NOTIFICATIONS_WEBHOOK_URL` | unset | URL for product notifications (approvals, quota pressure, 403 bursts). | no |
| `PRODUCT_NOTIFICATIONS_WEBHOOK_SECRET` | unset | HMAC secret for product notifications. | no |
| `PRODUCT_NOTIFICATION_403_WINDOW_SECONDS` | `300` | Window for counting 403 responses. | no |
| `PRODUCT_NOTIFICATION_403_THRESHOLD` | `25` | 403 responses in the window that trigger a notification. | no |
| `PRODUCT_NOTIFICATION_403_COOLDOWN_SECONDS` | `900` | Minimum gap between 403-burst notifications. | no |
| `PRODUCT_NOTIFICATION_BUDGET_WARN_RATIO` | `0.85` | Budget warning ratio. Not read by Community code in this repository. | no |
| `PRODUCT_NOTIFICATION_BUDGET_WARN_COOLDOWN_SECONDS` | `86400` | Budget warning cooldown. Not read by Community code in this repository. | no |
| `PRODUCT_NOTIFICATION_QUOTA_WARN_RATIO` | `0.9` | Quota warning ratio. Not read by Community code in this repository. | no |
| `PRODUCT_NOTIFICATION_QUOTA_WARN_COOLDOWN_SECONDS` | `86400` | Quota warning cooldown. Not read by Community code in this repository. | no |
| `ALERTMANAGER_WEBHOOK_URL` | unset | Alertmanager webhook for the notification test. Not read by Community code in this repository. | no |
| `PAGERDUTY_INTEGRATION_KEY` | unset | PagerDuty Events API v2 routing key. Not read by Community code in this repository. | no |
| `PAGERDUTY_EVENTS_API_URL` | `https://events.pagerduty.com/v2/enqueue` | PagerDuty enqueue URL. Not read by Community code in this repository. | no |

## Observability and search

| name | default | meaning | required for production |
|---|---|---|---|
| `PROMETHEUS_METRICS_ENABLED` | `false` | Expose Prometheus metrics at `/metrics`. | no |
| `METRICS_TOKEN` | unset | Bearer token required for `/metrics` when enabled; empty refuses all scrapes. | no |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | unset | Read directly from the environment. When set, the API exports OpenTelemetry traces to this endpoint. | no |
| `OTEL_SERVICE_NAME` | `ai-hub-api` | Read directly from the environment. Service name on exported traces. | no |
| `OPENAI_API_KEY` | unset | Enables semantic search embeddings. Empty means keyword-only search. | no |

## Commercial-only settings

These exist in the Settings class and the example files for the separately distributed Commercial package. The Community code in this repository does not read them (the edition and licence variables and the tenant isolation mode are read, but only to decide whether Commercial behaviour applies); setting them does not turn on the corresponding feature. The OIDC, SAML, SCIM and LDAP operations answer HTTP 403 in Community; see [EDITIONS.md](EDITIONS.md).

| name | default | meaning | required for production |
|---|---|---|---|
| `LICENSE_KEY` | unset | Commercial activation JWT. | no |
| `LICENSE_JWT_SECRET` | unset | Secret used to verify `LICENSE_KEY`. | no |
| `LICENSE_ENFORCEMENT` | `false` | Require a valid licence for Commercial features. | no |
| `TENANT_ISOLATION_MODE` | `off` | `off`, `organization`, `project` or `single_tenant`. Organisation and project isolation are Commercial; Community is single-tenant. | no |
| `DEFAULT_TENANT_ORGANIZATION_ID` | unset | Default organisation for `single_tenant` mode. Not read by Community code in this repository. | no |
| `TENANT_ADMIN_BYPASS` | `true` | Whether admins see all organisations. Not read by Community code in this repository. | no |
| `OIDC_ISSUER` | unset | OIDC issuer URL. Not read by Community code in this repository. | no |
| `OIDC_CLIENT_ID` | unset | OIDC client id. Not read by Community code in this repository. | no |
| `OIDC_CLIENT_SECRET` | unset | OIDC client secret. Not read by Community code in this repository. | no |
| `OIDC_CALLBACK_PATH` | `/api/v1/auth/oidc/callback` | OIDC callback path. Not read by Community code in this repository. | no |
| `OIDC_PROVISION` | `false` | Create a viewer on first OIDC login. Not read by Community code in this repository. | no |
| `OIDC_DOMAIN_ORG_MAPPING_ENABLED` | `false` | Map email domain to organisation slug. Not read by Community code in this repository. | no |
| `SAML_IDP_METADATA_URL` | unset | SAML IdP metadata URL. Not read by Community code in this repository. | no |
| `SAML_IDP_METADATA_PATH` | unset | SAML IdP metadata file path. Not read by Community code in this repository. | no |
| `SAML_SP_ENTITY_ID` | unset | SAML service-provider entity id. Not read by Community code in this repository. | no |
| `SAML_EMAIL_ATTRIBUTE_KEYS` | comma-separated list of common email claim names | SAML attributes tried, in order, to find the email. Not read by Community code in this repository. | no |
| `SAML_PROVISION` | `false` | Create a viewer on first SAML login. Not read by Community code in this repository. | no |
| `SAML_METADATA_ENTITY_ID` | unset | Pin one entity when IdP metadata has several. Not read by Community code in this repository. | no |
| `AUDIT_SYSLOG_HOST` | unset | UDP syslog host for audit forwarding. Not read by Community code in this repository. | no |
| `AUDIT_SYSLOG_PORT` | `514` | UDP syslog port. Not read by Community code in this repository. | no |
| `AUDIT_CEF_DEVICE_VENDOR` | `ShepHertz` | CEF device vendor field. Not read by Community code in this repository. | no |
| `AUDIT_CEF_DEVICE_PRODUCT` | `AIAssetHub` | CEF device product field. Not read by Community code in this repository. | no |
| `AUDIT_CEF_DEVICE_VERSION` | `1.0` | CEF device version field. Not read by Community code in this repository. | no |
| `INTEGRATION_SCHEDULER_ENABLED` | `false` | Poll integration sources on a schedule. Not read by Community code in this repository. | no |
| `INTEGRATION_SCHEDULER_TICK_SECONDS` | `60` | Scheduler tick. Not read by Community code in this repository. | no |
| `OUTBOUND_FANOUT_MAX_CONCURRENCY` | `8` | Concurrent outbound operations per request. Not read by Community code in this repository. | no |
| `OUTBOUND_RQ_ENABLED` | `false` | Use an RQ worker for outbound fan-out. Not read by Community code in this repository. | no |
| `OUTBOUND_RQ_QUEUE_NAME` | `hub_outbound` | RQ queue name. Not read by Community code in this repository. | no |
| `OUTBOUND_RQ_JOB_TIMEOUT_SECONDS` | `900` | RQ job timeout. Not read by Community code in this repository. | no |

## Image selection (production compose only)

Read by Compose when it interpolates `docker-compose.prod.yml`; not passed into the API process. No default: Compose refuses to start if any is unset. See [DOCKER.md](DOCKER.md#docker-composeprodyml-production).

| name | default | meaning | required for production |
|---|---|---|---|
| `AIHUB_IMAGE_REGISTRY` | none | Registry hostname of the images you built and pushed. | yes |
| `AIHUB_IMAGE_REPOSITORY_API` | none | API image repository, including namespace. | yes |
| `AIHUB_IMAGE_REPOSITORY_FRONTEND` | none | Frontend image repository, including namespace. | yes |
| `AIHUB_IMAGE_TAG` | none | Tag of both application images. | yes |
