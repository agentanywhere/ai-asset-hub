#!/usr/bin/env bash
# Run two fresh-stack Community batteries and compare every case status.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${AHUB_DETERMINISM_OUTPUT_DIR:-${ROOT}/.aihub-test/determinism}"
STACK="${ROOT}/scripts/test_stack.sh"
CATALOGUE="${ROOT}/docs/qa/AI_Asset_Hub_Functional_Test_Cases.xlsx"

cleanup() {
  "$STACK" down >/dev/null 2>&1 || true
}
on_exit() {
  local status=$?
  trap - EXIT
  cleanup
  exit "$status"
}
trap on_exit EXIT

mkdir -p "$OUT"
rm -f "$OUT"/*.json "$OUT"/*.xml "$OUT"/*.xlsx
: > "$OUT/timings.txt"
python "$ROOT/scripts/generate_functional_test_cases_xlsx.py"

run_battery() {
  local label="$1"
  local seed="${2:-}"
  local started_at=$SECONDS
  local disabled="${OUT}/${label}-disabled-metrics.json"
  local junit="${OUT}/${label}-playwright.xml"
  local results="${OUT}/${label}-results.json"
  local workbook="${OUT}/${label}-results.xlsx"

  cleanup
  AHUB_TEST_EDITION=community "$STACK" up core
  "$STACK" wait core
  python "$ROOT/scripts/capture_disabled_metrics_evidence.py" \
    --pass-label "$label" \
    --output "$disabled"
  cleanup

  AHUB_TEST_EDITION=community "$STACK" up core mail metrics
  "$STACK" wait core mail metrics

  (
    cd "$ROOT/frontend"
    rm -rf playwright-report test-results
    CI=true \
      PLAYWRIGHT_BASE_URL=http://localhost:19000 \
      PLAYWRIGHT_API_URL=http://localhost:19001 \
      PLAYWRIGHT_WORKERS=1 \
      npx playwright test
  )
  cp "$ROOT/frontend/playwright-report/junit.xml" "$junit"

  local command=(
    python "$ROOT/scripts/run_functional_test_cases.py"
    --edition community
    --playwright-junit "$junit"
    --write-results-json "$results"
    --junit-xml "${OUT}/${label}-functional.xml"
  )
  if [[ -n "$seed" ]]; then
    command+=(--shuffle-seed "$seed")
  fi
  env \
    AHUB_BASE_URL=http://localhost:19001 \
    AHUB_UI_URL=http://localhost:19000 \
    AHUB_ADMIN_EMAIL=admin@localhost \
    AHUB_ADMIN_PASSWORD='TestStackAdmin9!' \
    AHUB_PLT006_DISABLED_EVIDENCE="$disabled" \
    AHUB_PLAYWRIGHT_JUNIT="$junit" \
    AHUB_RESULTS_WORKBOOK_PATH="$workbook" \
    "${command[@]}"
  python "$ROOT/scripts/assert_functional_release_results.py" \
    "$results" \
    --catalogue "$CATALOGUE" \
    --profile community
  python "$ROOT/scripts/validate_catalogue_contracts.py" \
    --from-app \
    --results-xlsx "$workbook"
  printf '%s_seconds=%s\n' "$label" "$((SECONDS - started_at))" \
    | tee -a "$OUT/timings.txt"
}

run_battery baseline
run_battery shuffled 42

python "$ROOT/scripts/assert_harness_order_independence.py" \
  "$OUT/baseline-results.json" \
  "$OUT/shuffled-results.json"

python "$ROOT/scripts/assert_hub_keys.py" \
  --url http://localhost:19001/.well-known/hub-keys \
  --expected-kid hub-aihub-test-2026
AHUB_ADMIN_PASSWORD='TestStackAdmin9!' \
  python "$ROOT/examples/create_custody_receipt.py" \
  --hub-url http://localhost:19001 \
  --output "$OUT/custody-receipt.json"
python "$ROOT/scripts/sign_custody_receipt_in_stack.py" \
  "$OUT/custody-receipt.json"
python "$ROOT/examples/verify_custody.py" \
  "$OUT/custody-receipt.json" \
  --hub-url http://localhost:19001

echo "Determinism gate passed: two fresh-stack Community status maps are identical"
