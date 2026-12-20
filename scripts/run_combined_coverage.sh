#!/usr/bin/env bash
# Combined unit + integration coverage measurement (honest gate input).
# Uses docker-compose.cov.yml for Postgres + SeaweedFS (S3) + Azurite + Redis.
#
# Optional env for parallel CI matrix legs on one agent:
#   COV_PROJECT       compose project name (default aihub-cov)
#   COV_DB_PORT       host port for Postgres (default 19532)
#   COV_MINIO_PORT    host port for the S3 store, SeaweedFS (default 19110)
#   COV_AZURITE_PORT  host port for Azurite blob (default 10000)
#   COV_REDIS_PORT    host port for Redis (default 16380)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${ROOT}/docker-compose.cov.yml"
PROJECT="${COV_PROJECT:-aihub-cov}"
DB_PORT="${COV_DB_PORT:-19532}"
MINIO_PORT="${COV_MINIO_PORT:-19110}"
AZURITE_PORT="${COV_AZURITE_PORT:-10000}"
REDIS_PORT="${COV_REDIS_PORT:-16380}"
BACKEND="${ROOT}/backend"

export COV_PROJECT="$PROJECT"
export COV_DB_PORT="$DB_PORT"
export COV_MINIO_PORT="$MINIO_PORT"
export COV_AZURITE_PORT="$AZURITE_PORT"
export COV_REDIS_PORT="$REDIS_PORT"

cd "$ROOT"

usage() {
  cat <<'EOF'
Usage: ./scripts/run_combined_coverage.sh [up|down|measure|gate]

  up       Start Postgres + SeaweedFS + Azurite + Redis (aihub-cov or COV_PROJECT)
  down     Tear down volumes for this project
  measure  Run unit+integration with coverage combine (default)
  gate     measure + enforce Tier A / Tier B thresholds
EOF
}

compose() {
  docker compose -p "$PROJECT" -f "$COMPOSE_FILE" "$@"
}

cmd_up() {
  # Clear any prior instance of THIS project first, INCLUDING orphans — a
  # container for a service no longer in the compose file (e.g. a stray azurite
  # left on a self-hosted agent under this project name). Without
  # --remove-orphans such a container survives every `down` and keeps its host
  # port (10000) allocated, so the next `up` dies with
  # "Bind for 0.0.0.0:10000 failed: port is already allocated" (CI failure
  # 2026-08-13). Scoped to $PROJECT, so parallel legs and other agent work are
  # untouched.
  compose down -v --remove-orphans >/dev/null 2>&1 || true
  compose up -d --remove-orphans
  for i in $(seq 1 60); do
    if compose exec -T redis redis-cli ping 2>/dev/null | grep -q PONG; then
      echo "${PROJECT} redis ready on localhost:${REDIS_PORT}"
      break
    fi
    if [[ "$i" -eq 60 ]]; then
      echo "${PROJECT} redis failed to become ready" >&2
      return 1
    fi
    sleep 1
  done
  for i in $(seq 1 60); do
    if compose exec -T db pg_isready -U aihub -d aihub >/dev/null 2>&1; then
      # pg_isready can succeed before the first init transaction commits; brief settle.
      sleep 2
      echo "${PROJECT} db ready on localhost:${DB_PORT}"
      break
    fi
    if [[ "$i" -eq 60 ]]; then
      echo "${PROJECT} db failed to become ready" >&2
      return 1
    fi
    sleep 1
  done
  for i in $(seq 1 60); do
    # SeaweedFS answers /healthz on the S3 port once the gateway is up; the
    # container healthcheck also waits for the filer, so require both.
    if curl -sf "http://localhost:${MINIO_PORT}/healthz" >/dev/null 2>&1 \
      && [[ "$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q seaweedfs)" 2>/dev/null)" == "healthy" ]]; then
      echo "${PROJECT} seaweedfs ready on localhost:${MINIO_PORT}"
      break
    fi
    if [[ "$i" -eq 60 ]]; then
      echo "${PROJECT} seaweedfs failed to become ready on localhost:${MINIO_PORT}" >&2
      compose logs --no-color --tail 80 seaweedfs >&2 || true
      return 1
    fi
    sleep 1
  done
  for i in $(seq 1 60); do
    if python3 -c "import socket;s=socket.create_connection(('127.0.0.1',${AZURITE_PORT}),2);s.close()" >/dev/null 2>&1; then
      echo "${PROJECT} azurite ready on localhost:${AZURITE_PORT}"
      return 0
    fi
    sleep 1
  done
  echo "${PROJECT} azurite failed to become ready on localhost:${AZURITE_PORT}" >&2
  return 1
}

cmd_down() {
  compose down -v --remove-orphans
}

cmd_measure() {
  export TESTING=1
  export EDITION=community
  export TENANT_ISOLATION_MODE=off
  echo "combined coverage TENANT_ISOLATION_MODE=${TENANT_ISOLATION_MODE}"
  export ADMIN_EMAIL="${ADMIN_EMAIL:-admin@localhost}"
  export ADMIN_PASSWORD="${ADMIN_PASSWORD:-admin-change-me}"
  export ALLOW_INSECURE_DEFAULTS=true
  export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://aihub:aihub@localhost:${DB_PORT}/aihub}"
  export MINIO_ENDPOINT="${MINIO_ENDPOINT:-localhost:${MINIO_PORT}}"
  export MINIO_ACCESS_KEY="${MINIO_ACCESS_KEY:-aihubcov}"
  export MINIO_SECRET_KEY="${MINIO_SECRET_KEY:-aihubcov-minio-secret}"
  export MINIO_BUCKET="${MINIO_BUCKET:-aihub}"
  export REDIS_URL="${REDIS_URL:-redis://localhost:${REDIS_PORT}/0}"

  # Azurite (A2). Well-known emulator account; no live Azure credentials.
  export AZURE_BLOB_ENDPOINT="${AZURE_BLOB_ENDPOINT:-http://127.0.0.1:${AZURITE_PORT}/devstoreaccount1}"
  export AZURE_BLOB_ACCOUNT_NAME="${AZURE_BLOB_ACCOUNT_NAME:-devstoreaccount1}"
  export AZURE_BLOB_CONTAINER="${AZURE_BLOB_CONTAINER:-aihub-azurite}"
  export AZURE_BLOB_CREDENTIAL_REFERENCE="${AZURE_BLOB_CREDENTIAL_REFERENCE:-AIHUB_AZURITE_CONN}"
  export AIHUB_AZURITE_CONN="${AIHUB_AZURITE_CONN:-DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;BlobEndpoint=${AZURE_BLOB_ENDPOINT};}"

  cd "$BACKEND"
  PYTHON="${PYTHON:-python}"
  echo "combined coverage python: $($PYTHON --version 2>&1) ($PYTHON)"
  # Remove data files only — never delete .coveragerc (matched by naive .coverage* globs).
  find . -maxdepth 1 \( -name '.coverage' -o -name '.coverage.*' \) -delete 2>/dev/null || true
  "$PYTHON" "${ROOT}/scripts/assert_pytest_unit_count.py"
  # Retry Alembic on a wiped schema: a failed mid-migration leaves tables without
  # alembic_version, so a plain retry hits DuplicateTable.
  alembic_ok=0
  for i in 1 2 3 4 5; do
    if alembic upgrade head; then
      alembic_ok=1
      break
    fi
    echo "alembic upgrade head failed (attempt ${i}); recreating database…" >&2
    compose exec -T db psql -U aihub -d postgres -v ON_ERROR_STOP=1 -c \
      "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'aihub' AND pid <> pg_backend_pid();" \
      >/dev/null 2>&1 || true
    compose exec -T db psql -U aihub -d postgres -v ON_ERROR_STOP=1 -c \
      "DROP DATABASE IF EXISTS aihub; CREATE DATABASE aihub OWNER aihub;"
    sleep 1
  done
  if [[ "$alembic_ok" -ne 1 ]]; then
    echo "alembic upgrade head failed after retries" >&2
    return 1
  fi
  COVERAGE_FILE=.coverage.unit "$PYTHON" -m pytest tests/unit -m "not load and not integration" \
    --cov=app --cov-branch --cov-report=json:coverage-unit.json \
    --cov-config=.coveragerc -p no:cacheprovider -q
  COVERAGE_FILE=.coverage.integration "$PYTHON" -m pytest tests/integration \
    --cov=app --cov-branch --cov-report=json:coverage-integration.json \
    --cov-config=.coveragerc -p no:cacheprovider -q --tb=line
  # Keep unit and integration measurements separate, then combine their data.
  # parallel=true may add process suffixes; coverage combine discovers all
  # .coverage.* files in this directory.
  "$PYTHON" -m coverage combine
  "$PYTHON" -m coverage json -o coverage-combined.json
  "$PYTHON" -m coverage report
  "$PYTHON" "${ROOT}/scripts/check_coverage_tiers.py" --report coverage-combined.json "$@"
}

case "${1:-measure}" in
  up) cmd_up ;;
  down) cmd_down ;;
  measure)
    # Fresh volumes every measurement: reused aihub-cov DBs skip first-boot /
    # seed paths and swing Tier B (R1 saw 65.21% then 64.83% without a wipe).
    cmd_down
    cmd_up
    cmd_measure
    ;;
  gate)
    cmd_down
    cmd_up
    cmd_measure --enforce
    ;;
  -h|--help) usage ;;
  *) usage; exit 2 ;;
esac
