#!/usr/bin/env bash
#
# run_storage_matrix.sh — one command: storage suite against SeaweedFS (S3) + Azurite.
#
# No Azure account required. Provisions the test-stack MinIO and Azurite services
# when they are not already reachable, exports emulator env, then runs:
#
#   pytest backend/tests/integration/test_storage_backend_matrix.py
#
# This is NOT release evidence (use scripts/run_functional_test_cases.py for that).
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PROJECT="${AHUB_DOCKER_PROJECT:-aihub-test}"
COMPOSE=(docker compose -p "$PROJECT" -f docker-compose.test.yml)

MINIO_HOST_PORT="${MINIO_HOST_PORT:-19010}"
AZURITE_HOST_PORT="${AZURITE_HOST_PORT:-11000}"

need_up=0
if ! python3 -c "import socket;s=socket.create_connection(('127.0.0.1',${MINIO_HOST_PORT}),2);s.close()" 2>/dev/null; then
  need_up=1
fi
if ! python3 -c "import socket;s=socket.create_connection(('127.0.0.1',${AZURITE_HOST_PORT}),2);s.close()" 2>/dev/null; then
  need_up=1
fi

if [[ "$need_up" -eq 1 ]]; then
  echo "Starting SeaweedFS (S3) + Azurite via docker-compose.test.yml (project=${PROJECT})…"
  "${COMPOSE[@]}" up -d seaweedfs azurite
  for _ in $(seq 1 60); do
    if python3 -c "import socket;s=socket.create_connection(('127.0.0.1',${MINIO_HOST_PORT}),1);s.close()" 2>/dev/null \
      && python3 -c "import socket;s=socket.create_connection(('127.0.0.1',${AZURITE_HOST_PORT}),1);s.close()" 2>/dev/null; then
      break
    fi
    sleep 1
  done
fi

export MINIO_ENDPOINT="${MINIO_ENDPOINT:-localhost:${MINIO_HOST_PORT}}"
export MINIO_ACCESS_KEY="${MINIO_ACCESS_KEY:-aihubtest}"
export MINIO_SECRET_KEY="${MINIO_SECRET_KEY:-aihubtest-minio-secret}"
export MINIO_BUCKET="${MINIO_BUCKET:-aihub}"
export MINIO_SECURE="${MINIO_SECURE:-false}"

export AZURE_BLOB_ENDPOINT="${AZURE_BLOB_ENDPOINT:-http://127.0.0.1:${AZURITE_HOST_PORT}/devstoreaccount1}"
export AZURE_BLOB_ACCOUNT_NAME="${AZURE_BLOB_ACCOUNT_NAME:-devstoreaccount1}"
export AZURE_BLOB_CONTAINER="${AZURE_BLOB_CONTAINER:-aihub-matrix}"
export AZURE_BLOB_CREDENTIAL_REFERENCE="${AZURE_BLOB_CREDENTIAL_REFERENCE:-AIHUB_AZURITE_CONN}"
export AIHUB_AZURITE_CONN="${AIHUB_AZURITE_CONN:-DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;BlobEndpoint=${AZURE_BLOB_ENDPOINT};}"
export AZURITE_BLOB_ENDPOINT="${AZURITE_BLOB_ENDPOINT:-$AZURE_BLOB_ENDPOINT}"

# Matrix storage tests do not need Postgres; leave DATABASE_URL unset so
# conftest does not hard-exit on unrelated object-store credential mismatches.
unset DATABASE_URL || true
export TESTING=1

echo "════════════════════════════════════════════════════════════════"
echo " STORAGE MATRIX — SeaweedFS (s3) + Azurite (azure)"
echo " MINIO_ENDPOINT=${MINIO_ENDPOINT}"
echo " AZURE_BLOB_ENDPOINT=${AZURE_BLOB_ENDPOINT}"
echo "════════════════════════════════════════════════════════════════"

cd backend
# Prefer the project's Python; fall back to python3.
if command -v python >/dev/null 2>&1; then
  PY=python
else
  PY=python3
fi

exec "$PY" -m pytest tests/integration/test_storage_backend_matrix.py -v --tb=short "$@"
