![AI Asset Hub logo](logos/aai_logo.png)

# AI Asset Hub, Community edition

AI Asset Hub is a self-hosted registry and system of record that gives every
AI model, dataset, prompt, application, tool, artefact and module a stable
identity, a versioned history, a SHA-256 checksum over the bytes it holds, and
a signed custody receipt that anyone can verify from published keys.

**Naming.** This repository calls the product AI Asset Hub, and these
documents shorten it to "the Hub"; AgentAnywhere's materials also call the same
product Model Hub.

**It is for** a platform, ML or governance team that wants one self-hosted
place to record which AI assets exist, which exact bytes each version is, what
each was derived from, and who changed what, with evidence a third party can
check.

**It is not for** you if you need tenant isolation between organisations or
projects, single sign-on, compliance exports, or evaluation and experiment
tracking: those are Commercial and answer HTTP 403 here. It does not train,
serve or evaluate models; this repository is software you deploy yourself.

## Quick start

You need Docker with Compose v2, about 6 GB of memory for Docker, and free host
ports 9000, 9001, 9010 and 9432.

```sh
git clone https://github.com/agentanywhere/ai-asset-hub.git
cd ai-asset-hub
make demo
until curl -sf http://localhost:9001/api/health/ready >/dev/null; do sleep 3; done
```

Open <http://localhost:9000> and sign in as `admin@localhost` with the
password `admin-change-me`. These are development defaults from
`docker-compose.yml`, which sets `ALLOW_INSECURE_DEFAULTS=true`; without that
setting (or `DEBUG` or `TESTING`), the API refuses to start with them.

`make demo` runs `SEED_DEMO=true EDITION=community docker compose up -d --build`.
It needs no `.env` file. The recorded clean-clone run took 63 seconds from
clone to a working web interface
([clean-clone verification](docs/qa/OSS-CLEAN-CLONE-VERIFICATION.md)); the
first image build on your machine may take longer. Stop with `make down`.

**Warning.** The development stack generates its custody signing key inside the
API container and keeps no copy. Recreating that container, for example with
`make demo` after `make down`, creates a new key, and receipts signed under the
old one stop verifying. Configure a real key before anyone relies on a receipt:
[Sign and verify custody receipts](docs/how-to/sign-and-verify-custody-receipts.md).

Next, follow [Getting started](docs/QUICKSTART.md): register a model, upload
content, and verify a custody receipt yourself.

## What you get

- Seven asset families (models, datasets, prompts, applications, tools,
  artefacts, modules) with the same create, read, update, archive, restore,
  purge, version and lifecycle operations.
- Content custody: streamed or presigned uploads, external URIs, endpoints,
  inline content and references to other artefacts, with SHA-256
  verification on demand.
- Ed25519 custody receipts published for independent checking at
  `/.well-known/hub-keys`, and a stand-alone verifier in
  `examples/verify_custody.py`.
- One-hop lineage, an append-only audit log, search and discovery, and a
  module approval gate.
- A web interface, a REST API under `/api/v1`, a Python SDK and the `ahub` CLI
  (`sdk/python`), Docker Compose files and a Helm chart.

## What it does not do

- **Tenant isolation.** Community is single-tenant. Organisation and project
  isolation are Commercial; a write carrying `project_id` is refused with
  HTTP 400.
- **Sign every upload automatically.** The Hub signs automatically only when it
  pulls content from an `http` or `https` URI itself. A direct upload records a
  checksum; signing it is an explicit step, shown in the tutorials.
- **Commercial operations.** 89 operations, such as SSO, SCIM, compliance
  exports and whole-graph lineage, answer HTTP 403 with
  `{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}`.
  The Commercial package is distributed separately and is not in this
  repository.
- **TLS, backups and secret storage.** The Compose files publish plain HTTP.
  Those are yours to provide.

The full list, with the rough edges, is in
[Limits and non-goals](docs/explanation/limits-and-non-goals.md).

## Documentation

Start at the [documentation map](docs/README.md). The most used pages:

- [Getting started](docs/QUICKSTART.md) and
  [A model's life through the Hub](docs/tutorials/model-lifecycle.md)
- [How-to guides](docs/README.md#how-to-guides-get-a-task-done), including
  [running with Compose](docs/how-to/run-with-docker-compose.md) and
  [Helm](docs/how-to/deploy-with-helm.md)
- [Configuration](docs/CONFIGURATION.md), the [API tour](docs/reference/api-tour.md)
  and the [SDK reference](docs/reference/python-sdk.md)
- [Architecture](docs/explanation/architecture.md) and
  [Community and Commercial](docs/explanation/community-and-commercial.md)
- [FAQ](docs/FAQ.md) and [Troubleshooting](docs/TROUBLESHOOTING.md)

## Status

The current Community tree records release line `0.7.3` in `VERSION`. No
container images and no PyPI package are published: you build the images from
this repository and install the SDK from source. The Python SDK (0.6.0) and the
Helm chart (0.4.0) are versioned separately; see
[Versions and upgrades](docs/VERSIONING.md). The supported toolchain is
CPython 3.12 and Node.js 20.

## Contributing, security and conduct

Read [CONTRIBUTING.md](CONTRIBUTING.md), which includes a tour of the codebase,
and open an issue before building anything large. Report vulnerabilities
privately as described in [SECURITY.md](SECURITY.md), never in a public issue.
Participation is governed by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Where to
ask questions: [Support and community](docs/SUPPORT.md).

## Licence

Apache License, Version 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
Copyright ShepHertz Technologies Private Limited.
