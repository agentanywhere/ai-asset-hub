# Frequently asked questions

Short, direct answers. Each links to the page with the detail.

## Contents

- [About the product](#about-the-product)
- [Running it](#running-it)
- [Custody and receipts](#custody-and-receipts)
- [Users and access](#users-and-access)
- [Data and privacy](#data-and-privacy)
- [The project](#the-project)

## About the product

### Is AI Asset Hub the same thing as Model Hub?

Yes. This repository calls the product AI Asset Hub; some AgentAnywhere
materials call it Model Hub. These documents say "AI Asset Hub" or "the Hub".

### What does it actually do?

It records AI models, datasets, prompts, applications, tools, artefacts and
modules as assets with versions, keeps or points at their content, computes a
SHA-256 over bytes it holds, can sign that checksum so anyone can verify it,
links assets with lineage, and audits changes. See
[What an AI asset registry is](explanation/what-is-an-asset-registry.md).

### Does it train, serve or evaluate models?

No. It is a registry and system of record. Evaluation runs and experiment
tracking are Commercial operations that answer HTTP 403 in Community.

### Is the Community edition a trial?

No. The repository contains the complete Community backend, frontend,
migrations, SDK and deployment assets under Apache-2.0, and it boots and is
tested without the Commercial package. See
[Community and Commercial](explanation/community-and-commercial.md).

### Why do some routes return HTTP 403 with a Commercial Edition message?

They are Commercial operations, kept visible in the API schema and refused on
purpose, so a client gets one clear answer instead of an ambiguous 404. There
are 89 of them, listed in [Editions](EDITIONS.md).

### Can Community keep two teams' assets apart?

No. Community is single-tenant: every signed-in user sees the whole catalogue
their role allows. Organisation and project isolation are Commercial. Run
separate deployments if you need separation.

## Running it

### What do I need to run it?

Docker with Compose v2 and about 6 GB of memory for Docker. `make demo` is
enough; no `.env` file is needed. See [Getting started](QUICKSTART.md).

### Which database and storage does it support?

PostgreSQL 16 for the catalogue (the Compose files and chart use it), Redis for
rate limits and token revocation, and one object store per deployment: the
bundled SeaweedFS or another S3-compatible service, Azure Blob Storage
(`DEFAULT_STORAGE_BACKEND=azure`), or a local directory
(`DEFAULT_STORAGE_BACKEND=filesystem`). See [Configuration](CONFIGURATION.md).

### Can I run it without an object store?

Yes, on one machine. `docker compose -f docker-compose.lite.yml up -d --build`
runs Postgres, Redis, the API and the UI, and the API keeps content in a
directory on a volume. It is meant for development, evaluation and small
single-node installs: one API replica, one copy of each file, no
customer-managed keys. For production at scale keep SeaweedFS or another
S3-compatible store. See [Run without an object store](how-to/run-without-an-object-store.md).

### Are there published images or a PyPI package?

No. Build the images from this repository and install the SDK from source. See
[Run with Docker Compose](how-to/run-with-docker-compose.md#production) and
[Use the Python SDK](how-to/use-the-python-sdk.md).

### Can I run it on Kubernetes?

Yes, with the Helm chart in `deploy/helm/ai-asset-hub` (version 0.4.0). Supply
a signing key through it so receipts survive pod restarts:
[Deploy with Helm](how-to/deploy-with-helm.md).

### Where did these demo models come from, and how do I get rid of them?

`make demo` and the development Compose file set `SEED_DEMO=true`, which plants
an evaluation catalogue. `SEED_DEMO=false` only stops future planting; on a
development stack, `docker compose down -v` deletes the volumes and everything
in them. See [the demo catalogue](USER-GUIDE.md#the-demo-catalogue).

### Can I run more than one API replica?

Every replica must sign with the same key, so configure it through
`HUB_SIGNING_*` (the Helm chart refuses more than one replica without a
supplied key), and point all replicas at one Postgres, one object store and one
Redis. The filesystem storage backend supports one replica only. Nothing else in this repository tests a multi-replica deployment.

## Custody and receipts

### Do I have to upload my model files?

No. A version can record an external URI, an endpoint, inline text or a
reference to another artefact instead. Bytes uploaded through the API or
fetched into custody get a Hub-computed checksum; a presigned upload records
the checksum the client supplies. See [Custody and receipts](explanation/custody-and-receipts.md).

### Why is `signature_b64` null after I uploaded a file?

The Hub signs automatically only when it fetches a URI into custody itself. A
direct or presigned upload records a checksum; signing it is an explicit step. See
[Sign and verify custody receipts](how-to/sign-and-verify-custody-receipts.md#4-produce-a-receipt).

### Why did my receipts stop verifying after I restarted the stack?

On the development stack the signing key is generated inside the API container.
Recreating the container (for example `make down` then `make demo`) creates a
new key, and receipts signed under the old one no longer match the published
key. Configure a real key: [step 1 of the signing guide](how-to/sign-and-verify-custody-receipts.md#1-generate-a-signing-key).

### Can someone verify a receipt without an account on my Hub?

Yes. They need the receipt, Python with `cryptography`, and network access to
your `/.well-known/hub-keys`; `examples/verify_custody.py` does the rest.

## Users and access

### How do I give someone read-only access?

Create them with `"role": "viewer"` through `POST /api/v1/auth/register`. See
[Manage users and roles](how-to/manage-users-and-roles.md).

### How do I change a user's role later?

Community has no route for it; the update route is Commercial. Choose the role
at creation.

### Can I create a read-only API key for CI?

No. Only admins can mint API keys, and a key acts with its owner's admin
rights. Keep keys secret, one per pipeline, and revoke them when unused. A
consumer gate that only verifies receipts needs no key at all
([CI/CD gating](CONSUMER-CI.md)).

### Is there single sign-on?

Not in Community. OIDC, SAML, SCIM and LDAP are Commercial.

## Data and privacy

### Does the Hub send data anywhere?

Only where you configure it: webhooks you set, URIs you ask it to fetch, SMTP
for password reset, OpenTelemetry traces if you set an endpoint, and, if you
set `OPENAI_API_KEY`, search queries and asset names and descriptions to the
OpenAI embeddings API for semantic search.

### How do I back it up?

Back up Postgres, the object store (or, with the filesystem backend, the
`FILESYSTEM_ROOT` directory) and the signing key, from the same moment.
See [Back up, restore and upgrade](BACKUP-AND-UPGRADE.md).

## The project

### How are the release numbers checked?

The 385-case functional catalogue is generated from repository code, run twice
against fresh Community stacks, and checked by
`scripts/assert_functional_release_results.py`; custody receipts are verified
from published keys. Every figure, with its scope, is in the
[Measured report](MEASURED-REPORT.md).

### Where do I ask a question or report a bug?

See [Support and community](SUPPORT.md). Vulnerabilities go through the
private route in [SECURITY.md](../SECURITY.md).
