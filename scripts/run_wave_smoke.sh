#!/usr/bin/env bash
#
# run_wave_smoke.sh — fast per-wave feedback. NOT release evidence.
#
# Why this exists
# ---------------
# scripts/run_functional_test_cases.py is the catalogue harness: 385 workbook
# cases against a live stack. It takes a long time and it is correct that it
# does. That is the wrong instrument for confirming that one change works.
#
# This script runs only the gates that can go red because of the change in front of
# you, in minutes. It deliberately CANNOT write the functional workbook, so a smoke
# pass can never be mistaken for, or overwrite, release evidence.
#
# Nothing in the release battery is modified or invoked by this script.
#
# Usage
#   scripts/run_wave_smoke.sh --area custody
#   scripts/run_wave_smoke.sh --area edition --visual
#   scripts/run_wave_smoke.sh --tests "custody or signing" --specs custody-indicator.spec.ts
#   scripts/run_wave_smoke.sh --area signing --no-ui        # backend only, fastest
#
# Areas are shorthand for a pytest -k expression plus the Playwright specs that
# actually exercise the feature. Add one when a wave opens; they are cheap.
#
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# ---------------------------------------------------------------------------
# The landmine this script exists partly to disarm.
#
# run_functional_test_cases.py accepts a Playwright JUnit report via the
# AHUB_PLAYWRIGHT_JUNIT environment variable. If that variable is left pointing at
# a stale report from an earlier run, the harness treats it as authoritative
# external evidence and does not run Playwright at all — every UI case comes back
# Not Run rather than red. That silently cost hours during the R3 wave.
#
# A smoke run must never inherit it.
# ---------------------------------------------------------------------------
if [[ -n "${AHUB_PLAYWRIGHT_JUNIT:-}" ]]; then
  echo "note: ignoring inherited AHUB_PLAYWRIGHT_JUNIT=${AHUB_PLAYWRIGHT_JUNIT}"
  echo "      smoke runs always execute Playwright locally, never trust an external report."
fi
unset AHUB_PLAYWRIGHT_JUNIT

AREA=""
PYTEST_K=""
SPECS=""
RUN_UI=1
RUN_VISUAL=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --area)    AREA="${2:-}"; shift 2 ;;
    --tests)   PYTEST_K="${2:-}"; shift 2 ;;
    --specs)   SPECS="${2:-}"; shift 2 ;;
    --no-ui)   RUN_UI=0; shift ;;
    --visual)  RUN_VISUAL=1; shift ;;
    -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
    *)
      echo "error: unknown argument '$1'" >&2
      echo "hint: this script takes no workbook flags by design. For release evidence" >&2
      echo "      run scripts/run_functional_test_cases.py instead." >&2
      exit 2 ;;
  esac
done

# --- area map -------------------------------------------------------------
# area -> pytest -k expression :: playwright specs (space separated)
case "$AREA" in
  "")        : ;;
  custody)   PYTEST_K="${PYTEST_K:-custody or retrieval}"
             SPECS="${SPECS:-custody-indicator.spec.ts journey-model.spec.ts}" ;;
  signing)   PYTEST_K="${PYTEST_K:-signing or custody or well_known}"
             SPECS="${SPECS:-version-stamp.spec.ts}" ;;
  storage)   PYTEST_K="${PYTEST_K:-storage or azure or placement}"
             SPECS="${SPECS:-journey-model.spec.ts journey-dataset.spec.ts}" ;;
  edition)   PYTEST_K="${PYTEST_K:-edition or gating or lineage or audit or discovery}"
             SPECS="${SPECS:-journey-audit.spec.ts journey-rbac.spec.ts}" ;;
  ui)        PYTEST_K="${PYTEST_K:-false}"
             SPECS="${SPECS:-navigation.spec.ts ui-search-list.spec.ts smoke-public.spec.ts}" ;;
  tenancy)   PYTEST_K="${PYTEST_K:-tenant or isolation}"
             SPECS="${SPECS:-journey-tenant-isolation.spec.ts}" ;;
  *)
    echo "error: unknown --area '$AREA'" >&2
    echo "known areas: custody signing storage edition ui tenancy" >&2
    echo "or pass --tests <pytest -k expr> and --specs <spec files> directly." >&2
    exit 2 ;;
esac

if [[ -z "$AREA" && -z "$PYTEST_K" && -z "$SPECS" ]]; then
  echo "error: nothing selected. Pass --area, or --tests / --specs." >&2
  exit 2
fi

[[ $RUN_VISUAL -eq 1 ]] && SPECS="$SPECS visual-regression.spec.ts"

# --- result table ---------------------------------------------------------
declare -a GATE_NAME=() GATE_RESULT=()
FAILED=0

record() {
  GATE_NAME+=("$1"); GATE_RESULT+=("$2")
  [[ "$2" == "FAIL" ]] && FAILED=1
  return 0
}

run_gate() {
  local name="$1"; shift
  echo
  echo "──────── $name ────────"
  if "$@"; then record "$name" "PASS"; else record "$name" "FAIL"; fi
}

echo "════════════════════════════════════════════════════════════════"
echo " WAVE SMOKE — fast feedback only, NOT release evidence"
echo " area   : ${AREA:-<explicit>}"
echo " pytest : -k \"${PYTEST_K:-<none>}\""
echo " specs  : ${SPECS:-<none>}"
echo " started: $(date '+%Y-%m-%d %H:%M:%S')"
echo "════════════════════════════════════════════════════════════════"

# --- 1. static gates: cheapest, catch the most ----------------------------
run_gate "ruff (backend lint)" bash -c 'cd backend && ruff check app tests'
run_gate "tsc --noEmit (frontend types)" bash -c 'cd frontend && npx tsc --noEmit'

# --- 2. backend tests, narrowed to the change ------------------------------
if [[ -n "$PYTEST_K" && "$PYTEST_K" != "false" ]]; then
  run_gate "pytest unit (-k)" bash -c \
    "cd backend && python -m pytest tests/unit -k '$PYTEST_K' -q --no-header"

  if [[ -n "${DATABASE_URL:-}" ]]; then
    run_gate "pytest integration (-k)" bash -c \
      "cd backend && python -m pytest tests/integration -k '$PYTEST_K' -q --no-header"
  else
    record "pytest integration (-k)" "SKIP — DATABASE_URL unset"
    echo
    echo "note: integration tests need a live Postgres. Start the test stack with"
    echo "      scripts/test_stack.sh up   and export DATABASE_URL to include them."
  fi
fi

# --- 3. frontend unit ------------------------------------------------------
run_gate "jest (frontend unit)" bash -c 'cd frontend && npx jest --silent'

# --- 4. targeted Playwright ------------------------------------------------
if [[ $RUN_UI -eq 1 && -n "$SPECS" ]]; then
  run_gate "playwright (targeted)" bash -c \
    "cd frontend && npx playwright test $SPECS --reporter=line"
else
  record "playwright (targeted)" "SKIP — --no-ui or no specs"
fi

# --- summary --------------------------------------------------------------
echo
echo "════════════════════════════════════════════════════════════════"
echo " SMOKE SUMMARY"
echo "════════════════════════════════════════════════════════════════"
for i in "${!GATE_NAME[@]}"; do
  printf " %-34s %s\n" "${GATE_NAME[$i]}" "${GATE_RESULT[$i]}"
done
echo "════════════════════════════════════════════════════════════════"
echo
echo "This was a SMOKE run. The functional workbook was not written and no"
echo "coverage tier was measured. Before merging develop to main, run the"
echo "full battery:"
echo
echo "    python3 scripts/run_functional_test_cases.py"
echo

if [[ $FAILED -eq 1 ]]; then
  echo "RESULT: FAIL — fix before proceeding."
  exit 1
fi
echo "RESULT: smoke clean."
exit 0
