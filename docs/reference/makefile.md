# Makefile targets

Every target in the repository's `Makefile`, and exactly what it runs. Run
them from the repository root. `make` with no target runs `help`.
`scripts/check_docs.py` fails if a target is missing from this page.

| target | runs | needs |
|---|---|---|
| `help` | prints the list of main targets | |
| `demo` | `SEED_DEMO=true EDITION=community docker compose up -d --build` | Docker |
| `up` | `docker compose up -d` | Docker |
| `down` | `docker compose down` (volumes are kept) | Docker |
| `build` | `docker compose build` | Docker |
| `up-db` | `docker compose up -d db`, then prints the `DATABASE_URL` to export | Docker |
| `migrate` | `cd backend && alembic upgrade head` against your `DATABASE_URL` | backend requirements, a database |
| `test` | `test-backend-unit`, then `test-frontend`; no integration tests | Python 3.12, Node 20 |
| `test-backend` | `pip install -q -r requirements.txt`, then `python -m pytest tests/unit tests/integration -v` in `backend/` | a migrated database for the integration half |
| `test-backend-unit` | `pip install -q -r requirements.txt`, then `python -m pytest tests/unit -v` in `backend/` | Python 3.12 |
| `test-backend-integration` | refuses unless `DATABASE_URL` is set; then `pip install`, `alembic upgrade head` and `python -m pytest tests/integration -v` in `backend/` | a database, for example from `up-db` |
| `test-frontend` | `npm ci && npm run test` in `frontend/` | Node 20 |
| `lint` | `ruff check app tests` in `backend/`, then `npm run lint` in `frontend/` | Ruff, Node 20 |

**Note.** The `test-backend*` targets install the backend requirements into
whatever Python is active. Activate a virtual environment first.

The Compose stack the Docker targets control is described in
[Run with Docker Compose](../how-to/run-with-docker-compose.md); the test
targets in [Run the tests](../how-to/run-the-tests.md).
