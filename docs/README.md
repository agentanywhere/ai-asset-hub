# AI Asset Hub documentation

![Seven kinds of AI asset flow into AI Asset Hub, which versions, hashes and signs them and records lineage and audit events](img/hub-flow.svg)

**New here?** Take these three in order:

1. [Product tour](PRODUCT-TOUR.md): see it, two minutes.
2. [Getting started](QUICKSTART.md): run it and verify your first custody
   receipt, about fifteen minutes.
3. [A model's life through the Hub](tutorials/model-lifecycle.md): the whole
   story from Python, about thirty minutes.

**Looking for something?**

| I am | start with |
|---|---|
| deciding whether this fits | [What an AI asset registry is](explanation/what-is-an-asset-registry.md), [Limits and non-goals](explanation/limits-and-non-goals.md), [Community and Commercial](explanation/community-and-commercial.md) |
| running it for a team | [Docker Compose](how-to/run-with-docker-compose.md) or [Helm](how-to/deploy-with-helm.md), then [reverse proxy and TLS](how-to/put-behind-a-reverse-proxy.md), [signing key](how-to/sign-and-verify-custody-receipts.md) and [backups](BACKUP-AND-UPGRADE.md) |
| writing code against it | [Python SDK and CLI](how-to/use-the-python-sdk.md), [API tour](reference/api-tour.md), [errors](reference/errors.md) |
| gating a pipeline | [CI/CD on provenance](CONSUMER-CI.md) |
| reviewing its security | [Security model](explanation/security-model.md), [custody and receipts](explanation/custody-and-receipts.md), [roles and permissions](reference/roles-and-permissions.md) |
| stuck | [Troubleshooting by symptom](TROUBLESHOOTING.md), [FAQ](FAQ.md) |

The rest of this page is the map of every page, grouped by what you are trying to
do: tutorials to learn, how-to guides to get a task done, reference to look
something up, and explanation to understand why.

AI Asset Hub is called Model Hub in some AgentAnywhere materials. It is the same
product; these pages use "AI Asset Hub", or "the Hub" for short. New to the
vocabulary? Start with the [glossary](GLOSSARY.md).

## Tutorials: learn by doing

Do the first two in order, then pick the ones you need. Each has a single path
and ends with a result you can check.

| page | what you will have at the end |
|---|---|
| [Getting started](QUICKSTART.md) | a running Hub, a model you registered, uploaded content with a matching SHA-256, and a custody receipt you verified from published keys |
| [A model's life through the Hub](tutorials/model-lifecycle.md) | with the Python SDK: a dataset and a model linked by lineage, evidence attached, a version promoted and a later one superseding it, the audit trail read back, and an export bundle on disk |
| [Register and version a prompt template](tutorials/prompt-templates.md) | a prompt rendered with real values, published so it cannot be edited, and replaced by a newer version |
| [Publish a module through approval](tutorials/module-approval.md) | a packaged module with a bill of materials, refused before approval and downloadable after it |
| [Register an agent application](tutorials/agent-application.md) | an agent linked to its prompt and tool, and an answer to "what does this change touch?" |

## How-to guides: get a task done

| page | task |
|---|---|
| [Run with Docker Compose](how-to/run-with-docker-compose.md) | choose between the development and production Compose files and start each |
| [Run without an object store](how-to/run-without-an-object-store.md) | keep content in a directory on a volume with the filesystem backend: the lite Compose file, the Helm switch, checks and fixes |
| [Configure authentication and API keys](how-to/configure-authentication.md) | sign in, mint and revoke API keys, set token lifetime, rate limits and password reset mail |
| [Manage users and roles](how-to/manage-users-and-roles.md) | create users with a role, list them, and know what Community does not offer |
| [Use the Python SDK and CLI](how-to/use-the-python-sdk.md) | install the `ai_asset_hub` package and the `ahub` command, authenticate, and call the API for what it does not wrap |
| [Sign and verify custody receipts](how-to/sign-and-verify-custody-receipts.md) | configure a signing key, produce a receipt, verify it anywhere, and rotate the key |
| [Back up, restore and upgrade](BACKUP-AND-UPGRADE.md) | back up Postgres, the object store or filesystem store, and the signing key, restore them, upgrade and know the rollback limits |
| [Put the Hub behind TLS and a reverse proxy](how-to/put-behind-a-reverse-proxy.md) | publish one HTTPS origin, route the right paths, and set the public URL variables |
| [Deploy with Helm](how-to/deploy-with-helm.md) | install the chart, and know what it does and does not configure |
| [Gate your CI/CD pipeline on provenance](CONSUMER-CI.md) | publish from a pipeline and refuse a deployment whose receipt does not verify |
| [Run the tests](how-to/run-the-tests.md) | run backend unit and integration tests, frontend Jest, the count gate, coverage and the documentation checks |
| [Run the browser tests](testing-playwright.md) | start the test stack and run, debug and update the Playwright suite |
| [Extend the Hub](how-to/extend-the-hub.md) | add a storage backend, receive webhooks, and work with the Community and Commercial seam |
| [Troubleshooting by symptom](TROUBLESHOOTING.md) | fix startup, readiness, database, object storage, authentication, custody and test-gate failures |

## Reference: look it up

| page | contents |
|---|---|
| [Configuration](CONFIGURATION.md) | every environment variable the API, Compose files and example files use, with defaults; checked against the code by `scripts/check_docs.py` |
| [API tour](reference/api-tour.md) | the HTTP API by resource, with traced examples |
| [API reference](API-REFERENCE.md) | every operation, generated from the OpenAPI schema by `scripts/generate_api_reference.py` |
| [Python SDK reference](reference/python-sdk.md) | every public `Client` method and CLI command, and which ones do not match the API |
| [Data model](reference/data-model.md) | the database tables and how they relate |
| [Roles and permissions](reference/roles-and-permissions.md) | which role may call which operation, as implemented |
| [Errors and status codes](reference/errors.md) | problem codes, the edition 403 body, and other status codes |
| [Audit events](reference/audit-events.md) | every audit action name the Community code writes |
| [Makefile targets](reference/makefile.md) | what each `make` target runs |
| [Helm values](reference/helm-values.md) | every key in the chart's `deploy/helm/ai-asset-hub/values.yaml` |
| [Docker and Compose](DOCKER.md) | the five Compose files, ports, volumes, image pinning and signing-key generation |
| [Editions](EDITIONS.md) | the Community and Commercial feature split and all 89 Commercial operations; generated by `scripts/generate_editions.py` |
| [Measured report](MEASURED-REPORT.md) | every release number, how it was produced, and its limits |
| [Clean-clone verification](qa/OSS-CLEAN-CLONE-VERIFICATION.md) | the recorded run of the published setup from a fresh clone |

## Explanation: understand it

| page | question it answers |
|---|---|
| [Product tour](PRODUCT-TOUR.md) | what does it look like? Every main screen, with a recorded walk-through |
| [What an AI asset registry is](explanation/what-is-an-asset-registry.md) | what problem the Hub solves, and the core vocabulary |
| [User guide: the concepts behind the endpoints](USER-GUIDE.md) | asset families, versions and lifecycle, content custody, lineage, audit, search and the demo catalogue, in depth |
| [Architecture](explanation/architecture.md) | the components, how a request flows, where data is stored, and where signing and the edition gate sit |
| [Custody and receipts](explanation/custody-and-receipts.md) | what is signed, how a third party verifies it, and the key lifecycle |
| [Community and Commercial](explanation/community-and-commercial.md) | where the edition line sits and why, in the repository's own terms |
| [Security model](explanation/security-model.md) | what the Hub defends, how, and what it leaves to the operator |
| [The filesystem storage backend](explanation/filesystem-backend.md) | how content is kept in a local directory: layout, key mapping, atomic writes, presigned URLs, security and limits |
| [Limits and non-goals](explanation/limits-and-non-goals.md) | what the Hub does not do, and the known rough edges |
| [Design decisions](explanation/design-decisions.md) | the trade-offs behind the shape of the code |
| [Extension seams](EXTENDING.md) | the storage contract, the plugin seam, compatibility promises and what belongs in core |

## Project

| page | for |
|---|---|
| [FAQ](FAQ.md) | straight answers to the questions newcomers ask first |
| [Glossary](GLOSSARY.md) | every term these pages use |
| [Versions and upgrades](VERSIONING.md) | how the product, SDK and chart are versioned, and where changes are recorded |
| [Support and community](SUPPORT.md) | where to ask, how to report a bug, how to report a vulnerability |
| [Security policy](../SECURITY.md) | the private reporting route and what is in and out of scope |
| [Contributing](../CONTRIBUTING.md) | the codebase tour, development commands, checks and pull request rules |
| [Changelog](../CHANGELOG.md) | what changed in each release line |
| [Code of conduct](../CODE_OF_CONDUCT.md) | how participants are expected to behave |

## Keeping these pages true

`python scripts/check_docs.py` fails on a broken link or anchor, a page missing
from this map, an SDK call that does not exist, a configuration variable that
drifted from the code, or a Make target or Helm value missing from its
reference page. CI runs it on every pull request and on pushes to `main`. See
[Run the tests](how-to/run-the-tests.md#check-the-documentation).

The animated diagrams in `docs/img/` are generated by
`python docs/img/build_diagrams.py`. Edit that script, not the SVG files; CI
fails if they differ. The screenshots and the tour in `docs/img/ui/` come from a
running Community Hub. Replace them when a screen they show changes.
`docs/img/social-card.png` is the repository's social preview image.
