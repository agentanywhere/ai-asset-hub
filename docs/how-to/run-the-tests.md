# Run the tests

**Goal:** run the same checks CI runs, from the fast ones that need nothing to
the full-stack ones that need Docker.

**Prerequisites:** a clone, CPython 3.12, Node.js 20, and Docker with Compose
v2 for anything that needs a database or a running stack. Run every command
from the repository root unless it changes directory itself. CI pins these
versions in `.github/workflows/ci.yml`; other versions are untested.

| layer | command | needs |
|---|---|---|
| documentation | `python scripts/check_docs.py` | Python only |
| generated references | `python scripts/generate_api_reference.py --check`, `python scripts/generate_editions.py --check` | backend requirements |
| backend unit | `make test-backend-unit` | backend requirements |
| unit count gate | `python scripts/assert_pytest_unit_count.py` | backend requirements |
| backend integration | `make test-backend-integration` | a migrated Postgres |
| combined coverage gate | `EDITION=community ./scripts/run_combined_coverage.sh gate` | Docker |
| frontend | `make test-frontend` | Node 20 |
| browser | `npx playwright test` in `frontend/` | Docker, the test stack |
| SDK | `pytest tests/` in `sdk/python/` | the SDK's `dev` extra |
| functional catalogue | `bash scripts/run_community_determinism.sh` | Docker, Playwright |

## Contents

- [Check the documentation](#check-the-documentation)
- [Run the backend unit tests](#run-the-backend-unit-tests)
- [Run the backend integration tests](#run-the-backend-integration-tests)
- [Run the coverage gate](#run-the-coverage-gate)
- [Run the frontend tests](#run-the-frontend-tests)
- [Run the browser tests](#run-the-browser-tests)
- [Run the SDK tests](#run-the-sdk-tests)
- [Run the functional catalogue](#run-the-functional-catalogue)
- [Check that it worked](#check-that-it-worked)
- [If it did not work](#if-it-did-not-work)

## Check the documentation

```sh
python scripts/check_docs.py
```

It runs `scripts/check_document_references.py` (every repository path, Make
target and npm script a document names must exist), then checks anchors, that
every page under `docs/` is in the [documentation map](../README.md), that
every `client.…()` call in a Python example is a real SDK method, that
[Configuration](../CONFIGURATION.md) matches the `Settings` class, and that
every Make target and Helm value is in its reference page. It needs only the
standard library.

The two generated documents are checked by regenerating them in memory and
comparing:

```sh
python scripts/generate_api_reference.py --check
python scripts/generate_editions.py --check
```

The API reference generator imports the application, so it needs the backend
requirements installed at the pinned versions. A different FastAPI version can
render some schemas differently and report drift that CI would not.

## Run the backend unit tests

```sh
cd backend && pip install -r requirements.txt && cd ..
make test-backend-unit
```

`make test-backend-unit` installs the requirements quietly and runs
`python -m pytest tests/unit -v` in `backend/`. CI runs the selection with
markers and the Community edition:

```sh
EDITION=community TESTING=1 python -m pytest backend/tests/unit -m "not load and not integration" -q
```

Then the count gate, which refuses if the selected unit suite has shrunk below
its recorded floor (`UNIT_COLLECTED_FLOOR` in
`scripts/assert_pytest_unit_count.py`, currently 418):

```sh
python scripts/assert_pytest_unit_count.py
```

## Run the backend integration tests

Integration tests need Postgres, migrated with Alembic rather than created with
`create_all`, which omits CHECK constraints and leaves `alembic_version` empty:

```sh
make up-db
export DATABASE_URL=postgresql+asyncpg://aihub:aihub@localhost:9432/aihub
make test-backend-integration
```

`make test-backend` runs unit and integration together. `make test` runs the
backend unit tests and the frontend tests, but no integration tests.

## Run the coverage gate

```sh
EDITION=community ./scripts/run_combined_coverage.sh gate
```

It starts its own Postgres, SeaweedFS, Azurite and Redis from
`docker-compose.cov.yml` on separate ports, wipes their volumes, runs unit and
integration tests with coverage, combines them and enforces the floors in
`scripts/check_coverage_tiers.py`. Use `up`, `measure` and `down` to run the
steps separately. An unset `EDITION` takes the strictest floor.

## Run the frontend tests

```sh
make test-frontend
```

That runs `npm ci` and `npm run test` (Jest) in `frontend/`. `npm run test`
first runs two guard scripts, `frontend/scripts/assert-jest-coverage-scope.cjs`
and `frontend/scripts/assert-bounded-overrides.cjs`. CI also type-checks and
lints:

```sh
cd frontend && npx tsc --noEmit && npm run lint && npm run test -- --coverage --runInBand
```

## Run the browser tests

The Playwright suite runs against the isolated test stack on ports 19000 and
19001:

```sh
AHUB_TEST_EDITION=community ./scripts/test_stack.sh up core
./scripts/test_stack.sh wait core
cd frontend && npx playwright install chromium
PLAYWRIGHT_BASE_URL=http://localhost:19000 PLAYWRIGHT_API_URL=http://localhost:19001 \
  PLAYWRIGHT_WORKERS=1 npx playwright test
cd .. && ./scripts/test_stack.sh down
```

Keep one worker; parallel workers compete for one stack. Debugging, the
visual-regression baselines and the enterprise stack are covered in
[Browser tests (Playwright)](../testing-playwright.md). Playwright is pinned
to 1.59.1; see [CONTRIBUTING.md](../../CONTRIBUTING.md#mechanical-invariants).

## Run the SDK tests

```sh
cd sdk/python
pip install -e ".[dev]"
pytest tests/ -v
```

These tests mock HTTP with `pytest-httpx`; they do not need a Hub.

## Run the functional catalogue

The 385-case functional catalogue runs twice on fresh stacks, once in order and
once shuffled with seed 42, and the results must agree:

```sh
cd frontend && npm ci && npx playwright install chromium && cd ..
bash scripts/run_community_determinism.sh
```

Each Community result map must report `385/385 complete; Not Applicable=71,
Pass=314`. The storage adapters have their own matrix,
`./scripts/run_storage_matrix.sh`. Both are described in
[CONTRIBUTING.md](../../CONTRIBUTING.md#the-functional-catalogue) and
[Measured report](../MEASURED-REPORT.md).

## Check that it worked

Each command exits 0. The unit gate prints the selected count against the
floor, the documentation check prints `Documentation check passed`, and the
coverage gate prints the measured line and branch figures with their floors.

## If it did not work

See [Troubleshooting: tests and gates](../TROUBLESHOOTING.md#tests-and-gates).
The usual causes are an interpreter without the backend requirements (the count
gate then reports `pytest collection exited 2`), an unset `EDITION` for the
coverage gate, or an integration database that was not migrated.
