# Contributing

Contributions are accepted under Apache-2.0 and the Developer Certificate of
Origin 1.1. Sign every commit with `git commit -s` to certify that you have the
right to submit the work.

Please open an issue before building anything substantial. A conversation costs
less than a rejected branch, and [docs/EXTENDING.md](docs/EXTENDING.md) sets out
what we think belongs in this repository and what is better built outside it.

## Contents

- [Setting up](#setting-up)
- [A tour of the codebase](#a-tour-of-the-codebase)
- [Making the usual kinds of change](#making-the-usual-kinds-of-change)
- [Running the tests](#running-the-tests)
- [Checks that must pass before a pull request](#checks-that-must-pass-before-a-pull-request)
- [The functional catalogue](#the-functional-catalogue)
- [Before opening a pull request](#before-opening-a-pull-request)
- [Mechanical invariants](#mechanical-invariants)
- [Changes we decline](#changes-we-decline)
- [Commit style](#commit-style)
- [Documentation changes](#documentation-changes)
- [Reporting a vulnerability](#reporting-a-vulnerability)
- [Code of conduct](#code-of-conduct)
- [Developer Certificate of Origin](#developer-certificate-of-origin)

## Setting up

Docker with Compose v2, Python 3.12 and Node 20. The CI workflow pins those
versions, so anything else is untested.

```sh
cp .env.example .env
make up
```

Host ports in development are 9000 for the frontend, 9001 for the API, 9010 for
the S3 API (SeaweedFS) and 9432 for PostgreSQL. [docs/DOCKER.md](docs/DOCKER.md)
explains all four compose files.

CI keeps four independent failure domains: `tests` for Python and coverage,
`determinism` for two fresh-stack functional status maps, `ui` for Node and
browser behaviour, and `docker` for tests and a seeded demo using the shipping
images. Every job uploads its own evidence even when another job fails.

## A tour of the codebase

| path | what lives there |
|---|---|
| `backend/app/main.py` | the FastAPI application: middleware, router registration, the Commercial stub registration, health, edition, key document, dashboard and demo-seed routes |
| `backend/app/api/` | one router per area: `backend/app/api/auth_api.py`, `backend/app/api/lineage_api.py`, `backend/app/api/audit_api.py`, `backend/app/api/search_api.py`, `backend/app/api/discovery_api.py`, `backend/app/api/modules_api.py` and others. `backend/app/api/_asset_router.py` builds the shared catalogue routes for all seven families from the configs in `backend/app/api/asset_configs.py`; the per-family files (`backend/app/api/models_api.py` and so on) instantiate it and add extras. `backend/app/api/errors.py` defines the problem body |
| `backend/app/core/` | the rules: `backend/app/core/config.py` (every setting), `backend/app/core/startup_checks.py`, `backend/app/core/security.py` and `backend/app/core/auth.py` (authentication and roles), `backend/app/core/content_service.py` (attach, verify, download), `backend/app/core/custody.py` and `backend/app/core/signing.py` (custody policy and Ed25519), `backend/app/core/url_guard.py`, `backend/app/core/rate_limit.py`, `backend/app/core/token_revocation.py`, `backend/app/core/storage/` (backend protocol, S3 and Azure adapters, registry, placement), and the edition seams `backend/app/core/edition.py`, `backend/app/core/commercial_plugin.py`, `backend/app/core/commercial_routes.py`, `backend/app/core/tenancy.py` |
| `backend/app/models/`, `backend/app/schemas/` | SQLAlchemy models and Pydantic request and response models |
| `backend/app/workers/retrieval.py` | the URI-to-custody retrieval worker |
| `backend/app/seed.py` | the bootstrap admin, the demo user and the demo catalogue |
| `backend/alembic/versions/` | migrations, numbered `NNN_description.py` with matching revision ids |
| `backend/tests/unit/`, `backend/tests/integration/` | pytest suites; integration tests need a migrated Postgres |
| `frontend/app/` | Next.js App Router pages: `(dashboard)/` for the signed-in interface, `login/`, `quickstart/` |
| `frontend/components/`, `frontend/lib/api.ts`, `frontend/middleware.ts` | components, the typed API client, and the sign-in redirect |
| `frontend/__tests__/`, `frontend/e2e/` | Jest tests and the Playwright suite ([docs/testing-playwright.md](docs/testing-playwright.md)) |
| `sdk/python/` | the `ai_asset_hub` client, the `ahub` CLI and their tests |
| `scripts/` | generators (`scripts/generate_api_reference.py`, `scripts/generate_editions.py`, `scripts/generate_functional_test_cases_xlsx.py`), gates (the `assert_*` and `check_*` scripts), and stack drivers (`scripts/test_stack.sh`, `scripts/run_combined_coverage.sh`, `scripts/run_community_determinism.sh`, `scripts/run_storage_matrix.sh`) |
| `deploy/`, `docker/`, `examples/` | the Helm chart and Terraform module, test-stack support files, and runnable examples |
| `docs/` | the documentation; start at [docs/README.md](docs/README.md) |

How the parts fit at run time is in
[docs/explanation/architecture.md](docs/explanation/architecture.md).

## Making the usual kinds of change

**Add a field to an asset or version.** Add the column to the model in
`backend/app/models/`, add an Alembic revision in `backend/alembic/versions/`
that follows the numbering, add the field to the create, patch and read
schemas in `backend/app/schemas/`, and test it. Then regenerate the API
reference with `python scripts/generate_api_reference.py`.

**Add a route.** Add it to the right router in `backend/app/api/` (or a new
router registered in `backend/app/main.py`), protect it with
`require_roles(...)` or `get_current_user`, raise refusals with `raise_problem`
and a stable code, and write an audit event for any change. The integration
gate `backend/tests/integration/test_audit_coverage.py` fails for a mutating
route that records no audit action unless it is listed, with a reason, in
`scripts/audit_route_exemptions.txt`. Regenerate the API reference, and update
[the API tour](docs/reference/api-tour.md),
[roles](docs/reference/roles-and-permissions.md),
[errors](docs/reference/errors.md) and
[audit events](docs/reference/audit-events.md) as needed.

**Add a setting.** Add the field to `Settings` in `backend/app/core/config.py`,
add it to `.env.example` and `backend/.env.example`
(`backend/tests/unit/test_env_example_sync.py` checks both), and add a row to
[docs/CONFIGURATION.md](docs/CONFIGURATION.md) (`scripts/check_docs.py` checks
it). Pass it through the Compose files if a deployment needs it.

**Change the Commercial boundary.** Edit `COMMERCIAL_ROUTE_MANIFEST` in
`backend/app/core/commercial_routes.py`, then regenerate
[docs/EDITIONS.md](docs/EDITIONS.md) with `python scripts/generate_editions.py`.
Never move a security primitive or core object-model capability behind it.

**Change the documentation.** Edit the page, add it to
[docs/README.md](docs/README.md) if it is new, and run
`python scripts/check_docs.py`. Never edit `docs/API-REFERENCE.md` or
`docs/EDITIONS.md` by hand; change their generator. The animated diagrams in
`docs/img/` also have a generator, `docs/img/build_diagrams.py`.

## Running the tests

```sh
make test                    # backend unit tests and frontend tests
make test-backend-unit       # unit only, no database needed
make test-frontend           # Jest
```

Integration tests need PostgreSQL, and they need it migrated. `create_all`
alone omits CHECK constraints and leaves `alembic_version` empty, which breaks
content-block integrity tests and migration round-trips, so always upgrade
first:

```sh
make up-db
export DATABASE_URL=postgresql+asyncpg://aihub:aihub@localhost:9432/aihub
make test-backend-integration
```

## Checks that must pass before a pull request

```sh
# documentation: paths, links, anchors, map, configuration and generated-reference drift
python scripts/check_docs.py
python scripts/generate_api_reference.py --check
python scripts/generate_editions.py --check
python docs/img/build_diagrams.py --check

# backend
cd backend && ruff check app tests
cd backend && python -m pytest tests/unit -m "not load and not integration" -q

# selection floor: refuses if the unit suite has shrunk
python scripts/assert_pytest_unit_count.py

# combined unit + integration coverage, with the tier gate
EDITION=community ./scripts/run_combined_coverage.sh gate

# frontend
cd frontend && npm ci && npx tsc --noEmit && npm run lint && npm run test
```

`make lint` runs Ruff and the frontend linter together if you want the short
version.

## The functional catalogue

The catalogue workbook, the harness results, the JUnit XML and the
contract-validation report are all generated and all excluded from Git on
purpose. A committed artefact cannot be told apart from a hand-edited one.
Generate them, and run the assertion against the same run that produced them.
The determinism runner does this twice on fresh stacks, once in catalogue order
and once shuffled with seed 42:

```sh
cd frontend && npm ci && npx playwright install chromium && cd ..
bash scripts/run_community_determinism.sh
```

Each Community result map must report `385/385 complete; Not Applicable=71,
Pass=314`, and the final order-independence assertion must report zero status
disagreements.

Storage adapters have their own matrix, which exercises both shipped backends
against real services:

```sh
./scripts/run_storage_matrix.sh
```

## Before opening a pull request

1. Create a focused branch and keep unrelated changes out.
2. Preserve Community boot when the Commercial package is absent.
3. Preserve the Commercial route manifest and its HTTP 403 refusal.
4. Add or update tests for changed behaviour.
5. Run Ruff, the collected-count gate, backend tests, TypeScript, ESLint and
   Jest.
6. Use British English in public prose and do not use long dashes.

## Mechanical invariants

- The repository must not contain the Commercial package, overlay or
  proprietary licence.
- Published commands must be runnable from the documented directory.
- Playwright remains pinned to 1.59.1 until an upgrade pull request proves the
  watchdog and global teardown.
- Coverage and collected-test floors may only increase, and only after a fresh
  measurement. If a gate refuses, the answer is a test, not a lower floor.
- Functional release assertions must consume the workbook produced by the same
  run.
- Custody verification must use the published hub keys, never server-local key
  material.

## Changes we decline

Bundled proprietary code, hidden telemetry, credentials, internal
infrastructure details, generated evidence committed to Git, unbounded list
endpoints, silent audit gaps, weakened test floors, and changes that make
Community depend on an installed Commercial package.

We also decline moving a security primitive or a core object-model capability
behind the edition gate. The Commercial line is about organisational scale, not
about safety.

## Commit style

Write an imperative subject that states the reader problem solved, for example
`Reject stale custody receipts`. Explain consequential trade-offs in the body.

## Documentation changes

Public prose lives in the repository root and in `docs/`, organised as
tutorials, how-to guides, reference and explanation; the map is
[docs/README.md](docs/README.md). Keep every command runnable from the
directory it is documented in, keep every claim traceable to code or to a
measurement, and put measured numbers in
[docs/MEASURED-REPORT.md](docs/MEASURED-REPORT.md) with their scope rather than
scattering them. `python scripts/check_docs.py` must pass.

Full commands for every test layer are in
[docs/how-to/run-the-tests.md](docs/how-to/run-the-tests.md).

## Reporting a vulnerability

Not here, and not in a public issue. Follow [SECURITY.md](SECURITY.md).

## Code of conduct

Participation is governed by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Developer Certificate of Origin

By adding `Signed-off-by: Your Name <you@example.com>` you certify the
Developer Certificate of Origin 1.1 published at
<https://developercertificate.org/>.
