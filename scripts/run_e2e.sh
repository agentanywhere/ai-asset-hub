#!/usr/bin/env bash
# Run Playwright against the isolated enterprise test stack (DOCKER MANDATE).
# Usage:
#   ./scripts/run_e2e.sh              # up + wait + test + down
#   ./scripts/run_e2e.sh --keep       # leave stack up after tests
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEEP=0
for arg in "$@"; do
  case "$arg" in
    --keep) KEEP=1 ;;
  esac
done

cd "$ROOT"

cleanup() {
  if [[ "$KEEP" -eq 0 ]]; then
    (cd "$ROOT" && ./scripts/test_stack.sh down) || true
  fi
}
trap cleanup EXIT

export AHUB_TEST_EDITION="${AHUB_TEST_EDITION:-enterprise}"
export AHUB_TEST_WAIT_TIMEOUT="${AHUB_TEST_WAIT_TIMEOUT:-600}"
export PLAYWRIGHT_BASE_URL="${PLAYWRIGHT_BASE_URL:-http://localhost:19000}"
export PLAYWRIGHT_API_URL="${PLAYWRIGHT_API_URL:-http://localhost:19001}"
export E2E_ADMIN_EMAIL="${E2E_ADMIN_EMAIL:-admin@localhost}"
export E2E_ADMIN_PASSWORD="${E2E_ADMIN_PASSWORD:-TestStackAdmin9!}"
export PLAYWRIGHT_WORKERS="${PLAYWRIGHT_WORKERS:-1}"
export AHUB_MAILHOG_URL="${AHUB_MAILHOG_URL:-http://localhost:18025}"
# Prefer system Chrome when present so local runs survive Playwright CDN outages.
# CI continues to download Chromium unless PLAYWRIGHT_CHANNEL is set explicitly.
if [[ -z "${PLAYWRIGHT_CHANNEL:-}" && -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]]; then
  export PLAYWRIGHT_CHANNEL=chrome
fi
# Default to serial workers locally; parallel shards flaked on rate-limit + endpoint verify.

./scripts/test_stack.sh down >/dev/null 2>&1 || true
./scripts/test_stack.sh up idp mail
./scripts/test_stack.sh wait idp mail

cd frontend
npm install --no-fund --no-audit
if [[ -z "${PLAYWRIGHT_CHANNEL:-}" ]]; then
  npx playwright install chromium
fi
npx playwright test
cd "$ROOT"
