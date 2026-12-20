<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logos/agentanywhere-horizontal-dark.svg">
  <img alt="AgentAnywhere" src="logos/agentanywhere-horizontal-light.svg" width="300">
</picture>

# AI Asset Hub: open-source registry for AI models, datasets, prompts and agents, with signed provenance

**AI Asset Hub is a self-hosted, open-source (Apache-2.0) system of record for
AI assets.** It gives every model, dataset, prompt, application, tool, artefact
and module a stable identity, a versioned history, a SHA-256 checksum over the
bytes it holds, and a signed custody receipt that anyone can verify from
published keys.

Six months after a release, someone asks which exact model is running, what it
was trained on and who approved it. Most teams can find the name. The Hub is
for proving the rest.

| | |
|---|---|
| **What it is** | A registry and system of record for AI assets: web interface, REST API, Python SDK and `ahub` command line |
| **What it proves** | Which bytes a version is, that they have not changed, and that your Hub vouched for them |
| **What it tracks** | Seven asset families, versions and lifecycle, one-hop lineage, approvals for modules, and an append-only audit log |
| **Who it is for** | Platform, ML and governance teams who want one place to record AI assets, with evidence an outsider can check |
| **Runs on** | Your machine or cluster: Docker Compose, or the Helm chart for Kubernetes |
| **Licence** | Apache-2.0 |
| **Maintainer** | [ShepHertz Technologies](https://agentanywhere.ai) |

<p align="center">
  <img src="docs/img/hub-flow.svg" width="100%"
       alt="Models, datasets, prompts, applications, tools, artifacts and modules flow into AI Asset Hub, which gives each an identity and version, a SHA-256 over the bytes it holds, an Ed25519 signature, and lineage and audit records. Reviewers, CI/CD pipelines, teams and auditors use the result.">
</p>

[![CI](https://github.com/agentanywhere/ai-asset-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/agentanywhere/ai-asset-hub/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12-blue.svg)](backend/requirements.txt)

[Quick start](#quick-start) ·
[Product tour](docs/PRODUCT-TOUR.md) ·
[Documentation](docs/README.md) ·
[FAQ](docs/FAQ.md) ·
[Contributing](CONTRIBUTING.md)

---

## Quick start

You need Docker with Compose v2, about 6 GB of memory for Docker, and free host
ports 9000, 9001, 9010 and 9432.

```sh
git clone https://github.com/agentanywhere/ai-asset-hub.git
cd ai-asset-hub
make demo
until curl -sf http://localhost:9001/api/health/ready >/dev/null; do sleep 3; done
```

Open <http://localhost:9000> and sign in as `admin@localhost` with the password
`admin-change-me`. The Hub starts with a small demo catalogue. Stop it with
`make down`.

The recorded clean-clone run took 63 seconds from clone to a working web
interface ([clean-clone verification](docs/qa/OSS-CLEAN-CLONE-VERIFICATION.md));
the first image build on your machine may take longer.

> [!WARNING]
> These are development defaults, for your own machine only. The demo also
> creates its signing key inside the API container, so recreating that container
> makes earlier receipts stop verifying. Before anyone relies on a receipt,
> [configure a real key](docs/how-to/sign-and-verify-custody-receipts.md).

**Next:** [Getting started](docs/QUICKSTART.md) takes about fifteen minutes. You
register a model, upload its content and verify a custody receipt yourself.

---

## See it work

Sign in, open a model, check its stored bytes against the recorded checksum,
approve a module, and read it all back in the audit log.

![A tour of the AI Asset Hub web interface: signing in, the asset catalogue, a model's versions, verifying its checksum, approving a module and reading the audit log](docs/img/ui/tour.gif)

Screens, one by one: [the product tour](docs/PRODUCT-TOUR.md).

---

## How do I prove a model is the one we approved?

With a custody receipt. The Hub hashes the bytes it holds and signs that digest
with its Ed25519 key. The receipt is three fields. Anyone can check it against
the public key your Hub publishes at `/.well-known/hub-keys`, with no account
and no access to your database.

<p align="center">
  <img src="docs/img/custody-receipt.svg" width="100%"
       alt="The Hub fetches a file, hashes it with SHA-256 and signs the digest. The receipt holds the checksum, signature and key id. Anyone can fetch the public key and verify it. Changing one character of the digest makes verification fail with InvalidSignature.">
</p>

Change one character and the check fails:

<p align="center">
  <img src="docs/img/verify-terminal.svg" width="100%"
       alt="In a terminal, verify_custody.py prints Custody receipt verified. After one character of the receipt is changed the same command fails with InvalidSignature.">
</p>

Put the same check in a pipeline and an artefact that does not verify does not
ship: [gate your CI/CD on provenance](docs/CONSUMER-CI.md).

A receipt proves which bytes your Hub signed. It does not prove when, or that
the content is safe or licensed. What it does and does not prove is set out in
[Custody and receipts](docs/explanation/custody-and-receipts.md#what-a-receipt-proves-and-what-it-does-not).

---

## What you get

| | |
|---|---|
| **Seven asset families** | Models, datasets, prompts, applications, tools, artefacts and modules, all with the same create, version, archive, restore and purge operations |
| **Versions that stay put** | `draft`, `published`, `deprecated`, `retired`. Publishing freezes a version, and illegal moves are refused |
| **Honest custody** | Each version says whether the Hub holds the bytes or only points at them |
| **Checksums on demand** | Re-read the stored object and compare its SHA-256 whenever you like |
| **Signed receipts** | Ed25519, verifiable offline from a published key with a short stand-alone script |
| **Lineage** | What an asset came from and what uses it, one hop at a time |
| **Module approvals** | New module versions cannot be downloaded until an admin approves them |
| **Audit** | Catalogue changes are recorded in the same transaction as the change itself |
| **Search and discovery** | One search across every family, saved searches, recent and featured assets |
| **Several ways in** | Web interface, REST API under `/api/v1`, Python SDK and the `ahub` CLI |

<p align="center">
  <img src="docs/img/lineage.svg" width="100%"
       alt="Lineage example: the support-tickets dataset trained the ticket-router model, which is evaluated by an evaluation report and used by the support-desk-assistant application, which also uses a prompt and a tool.">
</p>

## What it does not do

We would rather you found out here than after installing it.

- **It does not train, serve or evaluate models.** It is a registry.
- **It does not isolate tenants.** Community is for one organisation. Every
  signed-in user sees the whole catalogue their role allows, and a write
  carrying `project_id` is refused with HTTP 400.
- **It does not sign every upload for you.** It signs automatically when it
  fetches content from an `http` or `https` address itself. A direct upload gets
  a checksum; signing it is an explicit step, shown in the tutorials.
- **It does not provide TLS, backups or secret storage.** The Compose files
  publish plain HTTP. See
  [putting it behind a reverse proxy](docs/how-to/put-behind-a-reverse-proxy.md).

The full list, with the rough edges:
[Limits and non-goals](docs/explanation/limits-and-non-goals.md).

## Community and Commercial

This repository is the whole Community edition. It is not a trial: it boots, runs
and is tested without any Commercial code. The line is drawn on organisational
scale, never on security or provenance.

| | Community (this repository) | Commercial |
|---|:---:|:---:|
| Seven-family catalogue, versions, lifecycle | ✅ | ✅ |
| Checksums, Ed25519 receipts and public verification | ✅ | ✅ |
| One-hop lineage, audit log, roles, API keys | ✅ | ✅ |
| REST API, Python SDK, CLI, web interface | ✅ | ✅ |
| Organisation and project isolation, budgets, quotas | | ✅ |
| Single sign-on (OIDC, SAML), SCIM, LDAP sync | | ✅ |
| Evaluation runs and experiment tracking | | ✅ |
| Compliance packs, whole-graph lineage, audit export | | ✅ |

The 89 Commercial operations stay visible in the API and answer HTTP 403 with a
clear message. The Commercial package is distributed separately. More in
[Community and Commercial](docs/explanation/community-and-commercial.md).

## Architecture

<p align="center">
  <img src="docs/img/architecture.svg" width="100%"
       alt="Browsers use the Next.js web interface; the SDK, command line and CI call the FastAPI service directly; a receipt verifier reads only public keys. The API keeps the catalogue in Postgres, bytes in object storage and rate limits in Redis.">
</p>

Every rule, permission, checksum and signature lives in one API. Content goes to
the bundled SeaweedFS, any S3-compatible store, Azure Blob Storage or a plain
directory. Details: [Architecture](docs/explanation/architecture.md).

## Documentation

| I want to | Start here |
|---|---|
| **Try it** | [Getting started](docs/QUICKSTART.md), then [a model's life through the Hub](docs/tutorials/model-lifecycle.md) |
| **Register prompts, modules or an agent** | [Prompt templates](docs/tutorials/prompt-templates.md), [module approval](docs/tutorials/module-approval.md), [an agent application](docs/tutorials/agent-application.md) |
| **Run it properly** | [Docker Compose](docs/how-to/run-with-docker-compose.md), [Helm](docs/how-to/deploy-with-helm.md), [reverse proxy and TLS](docs/how-to/put-behind-a-reverse-proxy.md), [backups](docs/BACKUP-AND-UPGRADE.md) |
| **Automate it** | [Python SDK and CLI](docs/how-to/use-the-python-sdk.md), [CI/CD gate](docs/CONSUMER-CI.md), [API tour](docs/reference/api-tour.md) |
| **Look something up** | [Configuration](docs/CONFIGURATION.md), [API reference](docs/API-REFERENCE.md), [errors](docs/reference/errors.md), [glossary](docs/GLOSSARY.md) |
| **Understand or extend it** | [Custody](docs/explanation/custody-and-receipts.md), [security model](docs/explanation/security-model.md), [extending the Hub](docs/how-to/extend-the-hub.md) |
| **Fix a problem** | [Troubleshooting](docs/TROUBLESHOOTING.md), [FAQ](docs/FAQ.md) |

Every page is on the [documentation map](docs/README.md).

## Status

`VERSION` records release line `0.7.3`. No container images and no PyPI package
are published yet: you build the images from this repository and install the SDK
from source. The Python SDK (0.6.0) and the Helm chart (0.4.0) have their own
versions; see [Versions and upgrades](docs/VERSIONING.md). The supported
toolchain is CPython 3.12 and Node.js 20.

Release figures, how each was produced and their limits are in the
[measured report](docs/MEASURED-REPORT.md).

## Contributing, security and conduct

Read [CONTRIBUTING.md](CONTRIBUTING.md), which includes a tour of the codebase,
and open an issue before building anything large. Report vulnerabilities
privately as described in [SECURITY.md](SECURITY.md), never in a public issue.
Participation is governed by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Where to
ask questions: [Support and community](docs/SUPPORT.md).

AgentAnywhere's materials also call this product Model Hub. It is the same thing.

## Licence

Apache License, Version 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
Copyright ShepHertz Technologies Private Limited.
