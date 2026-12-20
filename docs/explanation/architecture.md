# Architecture

How the Hub is put together: the processes, how a request flows through them,
where each kind of data lives, where signing happens, and where the edition
line is drawn in the code. File paths are given so you can check each claim.

## Contents

- [Components](#components)
- [Startup](#startup)
- [A request, end to end](#a-request-end-to-end)
- [Where data lives](#where-data-lives)
- [Custody and signing](#custody-and-signing)
- [The edition gate](#the-edition-gate)
- [Code layout](#code-layout)

## Components

![Browsers, the SDK and receipt verifiers reach one API, which keeps the catalogue in Postgres, content in object storage and rate limits in Redis](../img/architecture.svg)

The same picture with ports and paths:

```mermaid
flowchart LR
    browser["Browser"] --> frontend["Frontend<br/>Next.js 15, port 3000"]
    frontend -->|"same-origin /api/v1 and /.well-known/hub-keys, forwarded"| api
    clients["SDK, ahub CLI, curl, CI"] --> api["API<br/>FastAPI on Uvicorn, port 8000"]
    verifier["Receipt verifier<br/>examples/verify_custody.py"] -->|"GET /.well-known/hub-keys"| api
    api --> pg[("Postgres 16<br/>catalogue, versions, lineage,<br/>audit, users, key hashes")]
    api --> store[("Object storage<br/>SeaweedFS or any S3 API, Azure Blob, or a local directory")]
    api --> redis[("Redis<br/>rate limits, token revocation")]
    api -.->|"optional, EDITION=enterprise"| plugin["Commercial package<br/>aihub_commercial, not in this repository"]
```

| component | source | role |
|---|---|---|
| frontend | `frontend/` | the web interface; server-rendered pages call the API at `NEXT_PUBLIC_API_URL`; browser calls go to its own origin and are forwarded by the rewrites in `frontend/next.config.js` |
| API | `backend/app/main.py` | every rule, permission, checksum and signature; the only component that talks to the data stores |
| Postgres | `docker-compose.yml` service `db` | the system of record; schema owned by Alembic in `backend/alembic/` |
| object storage | `backend/app/core/storage/` | the bytes the Hub holds custody of; one backend per deployment in Community |
| Redis | `backend/app/core/rate_limit.py`, `backend/app/core/token_revocation.py` | sliding-window counters, revoked token ids, and per-user revocation cutoffs written on password change or reset |
| Commercial package | `backend/app/core/commercial_plugin.py` | absent in Community; when installed and licensed it registers its own routes |

There is no separate worker process in Community. Fetching a URI into custody
(`backend/app/workers/retrieval.py`) runs inside the API request that asked
for it.

## Startup

Two stages run before the API serves a request.

1. **The container entrypoint** (`backend/docker-entrypoint.sh`) runs
   `alembic upgrade head`, then `backend/scripts/check_schema_after_migrations.py` (at `/app/scripts/` in the image), then
   starts Uvicorn. A failed migration or a schema mismatch stops the container.
2. **The application lifespan** (`lifespan` in `backend/app/main.py`):
   - `validate_runtime_configuration` checks that the signing keystore is
     writable when no key is configured, and refuses to start, naming every
     offender, if a secret is a shipped default or begins `CHANGE_ME`, if
     `CORS_ORIGINS` contains `*`, or if demo mode is misconfigured, unless
     `DEBUG`, `TESTING` or `ALLOW_INSECURE_DEFAULTS` is set;
   - ensures the storage bucket exists;
   - creates the bootstrap admin if no user has `ADMIN_EMAIL`, and creates or
     deactivates the demo user to match `DEMO_MODE`;
   - plants the evaluation catalogue when `SEED_DEMO=true`;
   - starts Commercial services, which is a no-op without the plugin.

Route registration happens when the module is imported, before the lifespan;
see [the edition gate](#the-edition-gate).

## A request, end to end

Uploading content to a model version, as an example:

```mermaid
sequenceDiagram
    participant C as Client
    participant M as Middleware
    participant R as Route and dependencies
    participant S as Content service
    participant O as Object storage
    participant D as Postgres
    C->>M: POST /api/v1/models/{id}/versions/{vid}/content/upload
    M->>M: per-principal rate limit for bearer credentials
    M->>R: forward
    R->>D: resolve the credential to an active user
    R->>R: require editor or admin
    R->>S: attach_uploaded(version, file)
    S->>O: stream the bytes, computing SHA-256
    O-->>S: size and digest
    S->>D: record content_kind, storage_path, checksum_sha256
    R->>D: write the model.content.upload audit event
    R->>D: commit
    R-->>C: 200 with the version, checksum included
    M-->>C: X-AIHub-Edition header added
```

Points worth knowing:

- **Middleware**, outermost first: the edition header, metrics
  authentication, the per-principal rate limit (bearer tokens and the cookie;
  `X-API-Key` requests are not counted there), the 403-burst notifier, and CORS
  (`backend/app/main.py`).
- **Authentication** is a FastAPI dependency (`backend/app/core/security.py`): a
  bearer token or cookie is decoded and checked against the Redis revocation
  list; otherwise an `X-API-Key` is hashed and looked up. `require_roles(...)`
  then checks the user's role.
- **One transaction.** The change and its audit event share a database
  session. `CommitBeforeResponseRoute` (`backend/app/core/unit_of_work.py`)
  commits inside the handler, before the response is sent, so a client never
  receives a success for a write that was not committed.
- **Errors** are raised as HTTP exceptions with a problem body; anything
  unhandled becomes a generic HTTP 500 with the cause in the log only.

## Where data lives

| data | store | lifetime |
|---|---|---|
| assets, versions, lineage edges, audit events, users, API key hashes, saved searches | Postgres | until deleted; audit is append-only through the API |
| uploaded bytes and custody copies | object storage, key `custody/{type}/{version_id}/blob` for URI ingests | until the version's content is detached, the draft version deleted, or the asset purged |
| pointers (external URIs, endpoints) | Postgres only | the Hub holds no bytes |
| revoked token ids, per-user revocation cutoffs, rate-limit counters | Redis | until the affected tokens would have expired; counters for their window |
| the signing key | `HUB_SIGNING_*` environment variables, or a PEM file at `HUB_SIGNING_KEY_PATH` | as long as you keep it |

The data model is in [Data model](../reference/data-model.md); backup of each
store in [Back up, restore and upgrade](../BACKUP-AND-UPGRADE.md).

## Custody and signing

```mermaid
flowchart TD
    upload["Direct upload<br/>POST .../content/upload"] --> hash1["API streams to storage<br/>and computes SHA-256"]
    hash1 --> rec1["checksum recorded<br/>not signed"]
    uri["URI attach<br/>POST .../content/external-uri"] --> policy{"custody mode<br/>backend/app/core/custody.py"}
    policy -->|reference| ptr["pointer recorded<br/>no bytes, no signature"]
    policy -->|"custody, http or https"| fetch["retrieval worker fetches,<br/>hashes and stores the bytes"]
    policy -->|"custody, other scheme"| ptr2["pointer kept<br/>retrieval_status unsupported_scheme"]
    fetch --> sign["sign sha256:hex with the<br/>Hub Ed25519 key"]
    rec1 -.->|"explicit step: sign_checksum<br/>inside the API container"| sign
    sign --> receipt["receipt: checksum_sha256,<br/>signature_b64, signing_key_id"]
    keys["GET /.well-known/hub-keys<br/>public key and kid"] --> verify["anyone verifies<br/>with the receipt and the URL"]
    receipt --> verify
```

The key is resolved once per process in `backend/app/core/signing.py`:
environment variables first, then the key file, then a newly generated key that
is written to the key file and published as `hub-dev-…`. The private key never
leaves the API process; the key document publishes only the public half. The
full model, including what the signature does and does not prove, is in
[Custody and receipts](custody-and-receipts.md).

## The edition gate

```mermaid
flowchart TD
    import["import backend/app/main.py"] --> core["include the Community routers"]
    core --> snap["snapshot the registered routes"]
    snap --> activate{"activate_commercial_plugin"}
    activate -->|"EDITION is community"| none["no plugin"]
    activate -->|"enterprise, package missing"| none
    activate -->|"enterprise, licence invalid"| none
    activate -->|"enterprise, installed, licensed"| reg["plugin registers its routes"]
    none --> stubs["register_commercial_route_stubs"]
    reg --> stubs
    stubs --> result["every manifest operation the plugin did not claim<br/>answers HTTP 403 with the edition message"]
```

`COMMERCIAL_ROUTE_MANIFEST` in `backend/app/core/commercial_routes.py` lists the
89 Commercial operations. Inside Community code, a few seams ask the plugin for
an implementation and fall back to the Community behaviour when there is none:
tenancy predicates (`backend/app/core/tenancy.py`, unrestricted), legal holds
(`backend/app/core/governance_retention.py`, none), audit forwarding
(`backend/app/core/siem_audit.py`, nothing), and multi-backend placement
(`require_multi_backend_orchestration` in `backend/app/core/edition.py`, 403).
Why the line sits where it does: [Community and Commercial](community-and-commercial.md).

## Code layout

| path | contents |
|---|---|
| `backend/app/main.py` | application, middleware, health, edition, key document, dashboard and demo-seed routes |
| `backend/app/api/` | routers; `backend/app/api/_asset_router.py` builds the shared routes for all seven families from the configs in `backend/app/api/asset_configs.py` |
| `backend/app/core/` | configuration, security, custody, signing, content service, storage, rate limits, URL guard, edition seams |
| `backend/app/models/` | SQLAlchemy models |
| `backend/app/schemas/` | Pydantic request and response models |
| `backend/app/workers/retrieval.py` | the URI-to-custody retrieval worker |
| `backend/alembic/versions/` | migrations |
| `frontend/app/`, `frontend/components/`, `frontend/lib/api.ts` | pages, components and the API client of the web interface |
| `sdk/python/` | the Python SDK and `ahub` CLI |
| `deploy/helm/ai-asset-hub/`, `deploy/terraform/` | Kubernetes chart and an AWS Terraform module |

A longer tour, aimed at contributors, is in
[CONTRIBUTING.md](../../CONTRIBUTING.md#a-tour-of-the-codebase).
