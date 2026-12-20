# AI Asset Hub Community common targets
# Usage: make help (lists the main targets)

.PHONY: demo up down build test test-backend test-frontend migrate lint help

# Default: show help
help:
	@echo "Targets:"
	@echo "  demo            Build and start the seeded Community demo"
	@echo "  up              Start all services (docker compose up -d)"
	@echo "  down            Stop all services"
	@echo "  build           Build backend + frontend images"
	@echo "  up-db           Start only the database (for local integration tests)"
	@echo "  test            Run backend unit tests and frontend tests (no integration tests)"
	@echo "  test-backend    Run backend unit and integration tests (integration needs a database; set DATABASE_URL)"
	@echo "  test-backend-unit         Run backend unit tests only (no database needed)"
	@echo "  test-backend-integration  Run migrations, then backend integration tests (requires DATABASE_URL)"
	@echo "  test-frontend   Run frontend tests (Jest)"
	@echo "  migrate         Run Alembic migrations (requires db up)"
	@echo "  lint            Lint backend and frontend"

demo:
	SEED_DEMO=true EDITION=community docker compose up -d --build

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

# Backend: unit tests always; integration tests need Postgres (set DATABASE_URL or run: make up-db then make test-backend)
test-backend:
	cd backend && pip install -q -r requirements.txt && python -m pytest tests/unit tests/integration -v

# Run only unit tests (no DB required)
test-backend-unit:
	cd backend && pip install -q -r requirements.txt && python -m pytest tests/unit -v

# Run integration tests (requires DATABASE_URL, e.g. postgresql+asyncpg://aihub:aihub@localhost:9432/aihub after make up-db).
# Always alembic-upgrade first: create_all alone omits CHECK constraints and leaves alembic_version empty,
# which breaks content-block integrity tests and migration round-trips on the shared DB.
test-backend-integration:
	@test -n "$$DATABASE_URL" || (echo "Set DATABASE_URL (e.g. export DATABASE_URL=postgresql+asyncpg://aihub:aihub@localhost:9432/aihub)" && exit 1)
	cd backend && pip install -q -r requirements.txt && alembic upgrade head && python -m pytest tests/integration -v

# Start only db for local integration tests
up-db:
	docker compose up -d db
	@echo "Wait for DB to be ready, then: export DATABASE_URL=postgresql+asyncpg://aihub:aihub@localhost:9432/aihub && make test-backend-integration"

test-frontend:
	cd frontend && npm ci && npm run test

test: test-backend-unit test-frontend
	@echo "Run integration tests with: make up-db, set DATABASE_URL, then make test-backend-integration"

migrate:
	cd backend && alembic upgrade head

lint:
	cd backend && ruff check app tests
	cd frontend && npm run lint
