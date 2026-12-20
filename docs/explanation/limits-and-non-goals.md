# Limits and non-goals

What the Hub does not do, on purpose or not yet, in one place. Each item says
which kind it is: a **non-goal** (outside what the Hub is for), **Commercial**
(provided by the separate package, HTTP 403 here), or a **current limit**
(a property of this code that you should plan around).

## Non-goals

- **Training, serving or evaluating models.** The Hub records what exists and
  what it was derived from. It runs no model.
- **Being your object store.** It stores bytes it takes custody of, in the
  object storage you give it, but it is not a general-purpose file store and
  is not designed for multi-gigabyte transfers through the API.
- **Judging what it records.** Licences, tags, model cards, evaluation numbers
  and external URIs are recorded as supplied. The Hub verifies bytes it holds,
  not claims about them.
- **Operating it for you.** This repository is software you deploy and run
  yourself.
- **Telemetry.** The contribution rules decline telemetry and phone-home
  calls. The outbound calls the API makes are ones you configure or trigger:
  webhooks, custody fetches, SMTP, embeddings and tracing.

## Commercial

Organisation and project isolation, SSO (OIDC and SAML), SCIM and LDAP,
cross-tenant governance, legal holds and retention, catalogue approval
workflow, integration sources and mirroring, evaluation and experiment
tracking, compliance packs and PDF and CEF exports, whole-graph lineage, audit
pruning, multi-backend storage placement, and runtime observability reports.
See [Community and Commercial](community-and-commercial.md).

## Current limits

**Deployment**

- No container images or PyPI package are published; you build the images and
  install the SDK from source.
- The development Compose stack generates its signing key inside the API
  container; recreating the container changes the key and earlier receipts
  stop verifying.
- The Helm chart has no values for SMTP, semantic search, metrics, webhooks or
  custody settings, and without a supplied signing key it runs only one API
  replica. See [Deploy with Helm](../how-to/deploy-with-helm.md#what-the-chart-does-not-do).
- The object store in the Compose files and the Helm chart is a single-node
  SeaweedFS (Apache-2.0): one process, no replication, no erasure coding. It is
  a third-party image whose maintenance this repository does not control; you
  can point the Hub at any other S3-compatible store instead
  ([Docker and Compose](../DOCKER.md#tags-and-pinning)).
- `GET /api/health/ready` checks Postgres only, not object storage or Redis,
  except with the filesystem storage backend, where it also probes the store.
- The opt-in filesystem storage backend (`DEFAULT_STORAGE_BACKEND=filesystem`)
  is single node: one API replica, one copy of each file, no replication or
  erasure coding, no ReadWriteMany or NFS volume, no customer-managed keys
  (refused), no per-version bucket or region placement (refused), and its
  presigned URLs carry every byte through the API. See
  [The filesystem storage backend](filesystem-backend.md#what-it-does-not-do).
- Presigned URLs are signed for `MINIO_ENDPOINT`, which in the Compose files is
  an internal hostname that outside clients cannot reach. (With the filesystem
  backend they point at `API_PUBLIC_URL` instead.)

**Custody and receipts**

- Direct and presigned uploads are not signed automatically; only the URI-ingest
  retrieval worker signs. Signing an upload is a manual step inside the API
  container. A presigned upload also records only the checksum the client
  supplies at commit; run `…/content/verify` to have the Hub recompute it.
- The retrieval worker fetches only `http` and `https`, inside the request, one
  attempt at a time.
- The key document publishes exactly one key, so rotation breaks verification
  of older receipts from that document.
- A receipt carries no timestamp and no asset or version identity.
- `examples/verify_custody.py` reports a mismatch as a bare
  `InvalidSignature` traceback; the exit code is correct.

**Catalogue**

- Lineage queries are one hop at a time.
- Users cannot be given a new role, deactivated or deleted through the API.
- API keys always carry admin rights.
- Semantic search needs `OPENAI_API_KEY`. With it, search queries, and asset
  names and descriptions during `POST /api/v1/embed/backfill`, are sent to the
  OpenAI embeddings API. Without it, search is keyword-only.

**SDK and CLI**

- The SDK does not wrap every API operation: lineage, audit, users, API keys,
  version `PATCH` and the non-upload content kinds need direct API calls. See
  [the SDK reference](../reference/python-sdk.md#what-the-sdk-does-not-cover).

**Operations**

- Rolling back an upgrade means restoring a backup; downgrade migrations are
  not a supported path ([details](../BACKUP-AND-UPGRADE.md#rollback-limits)).
- There is no long-term-support line; security fixes go to the latest release
  of the default branch ([SECURITY.md](../../SECURITY.md#supported-version)).

The measured state of the test suites, with their own limitations, is in
[Measured report](../MEASURED-REPORT.md#limitations-stated-before-someone-else-finds-them).
