#!/usr/bin/env bash
# Manage the isolated functional-test stack (docker-compose.test.yml).
# Project name is always aihub-test. Volumes are removed on down/reset.
# Compatible with Bash 3.2 (macOS /bin/bash) and Bash 4+.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${ROOT}/docker-compose.test.yml"
PROJECT="aihub-test"
WAIT_TIMEOUT_SEC="${AHUB_TEST_WAIT_TIMEOUT:-300}"

API_URL="${AHUB_BASE_URL:-http://localhost:19001}"
UI_URL="${AHUB_UI_URL:-http://localhost:19000}"
KEYCLOAK_URL="${AHUB_TEST_KEYCLOAK_URL:-http://localhost:19180}"
MAILHOG_URL="${AHUB_TEST_MAILHOG_URL:-http://localhost:18025}"
MLFLOW_URL="${AHUB_TEST_MLFLOW_URL:-http://localhost:15000}"
METRICS_TOKEN="${AHUB_TEST_METRICS_TOKEN:-aihub-test-metrics-token}"

# Global profile list for the current command (Bash 3-safe).
PROFILES=()

cd "$ROOT"

compose() {
  docker compose -p "$PROJECT" -f "$COMPOSE_FILE" "$@"
}

usage() {
  cat <<'EOF'
Usage: ./scripts/test_stack.sh <command> [profiles...]

Commands:
  up [profiles...]   Start stack (default profile: core).
                     Extra profiles: idp mail mlflow metrics
  down               Stop stack and remove volumes (clean second run).
  wait [profiles...] Poll health endpoints until ready or timeout.
  logs [service]     Tail compose logs.
  reset              down + up with the same profiles as last up (or core).

Environment:
  AHUB_TEST_EDITION              community|enterprise (default: enterprise)
  AHUB_TEST_TENANT_ISOLATION     default organization for enterprise
  AHUB_TEST_METRICS_ENABLED      set automatically when metrics profile is used
  AHUB_TEST_WAIT_TIMEOUT         seconds (default 300)
EOF
}

set_profiles() {
  PROFILES=()
  if [[ $# -eq 0 ]]; then
    PROFILES=(core)
  else
    PROFILES=("$@")
  fi
  local has_core=0 p
  for p in "${PROFILES[@]}"; do
    if [[ "$p" == "core" ]]; then
      has_core=1
      break
    fi
  done
  if [[ $has_core -eq 0 ]]; then
    PROFILES=(core "${PROFILES[@]}")
  fi
}

load_last_profiles() {
  PROFILES=()
  if [[ -f "${ROOT}/.aihub-test/last_profiles" ]]; then
    while IFS= read -r line || [[ -n "$line" ]]; do
      [[ -n "$line" ]] && PROFILES+=("$line")
    done < "${ROOT}/.aihub-test/last_profiles"
  fi
  if [[ ${#PROFILES[@]} -eq 0 ]]; then
    PROFILES=(core)
  fi
}

profile_args() {
  local p
  for p in "$@"; do
    printf -- '--profile %s ' "$p"
  done
}

export_for_profiles() {
  local p
  export AHUB_TEST_EDITION="${AHUB_TEST_EDITION:-enterprise}"
  if [[ "$AHUB_TEST_EDITION" == "community" ]]; then
    export AHUB_TEST_TENANT_ISOLATION="${AHUB_TEST_TENANT_ISOLATION:-off}"
  else
    export AHUB_TEST_TENANT_ISOLATION="${AHUB_TEST_TENANT_ISOLATION:-organization}"
  fi
  export AHUB_TEST_METRICS_ENABLED="${AHUB_TEST_METRICS_ENABLED:-false}"
  unset AHUB_TEST_SMTP_HOST AHUB_TEST_SMTP_PORT || true
  unset AHUB_TEST_OIDC_ISSUER AHUB_TEST_OIDC_CLIENT_ID AHUB_TEST_OIDC_CLIENT_SECRET AHUB_TEST_OIDC_PROVISION || true
  unset AHUB_TEST_SAML_IDP_METADATA_URL || true
  for p in "$@"; do
    if [[ "$p" == "metrics" ]]; then
      export AHUB_TEST_METRICS_ENABLED=true
    fi
    if [[ "$p" == "mail" ]]; then
      export AHUB_TEST_SMTP_HOST="${AHUB_TEST_SMTP_HOST:-mail}"
      export AHUB_TEST_SMTP_PORT="${AHUB_TEST_SMTP_PORT:-1025}"
    fi
    if [[ "$p" == "idp" ]]; then
      export AHUB_TEST_OIDC_ISSUER="${AHUB_TEST_OIDC_ISSUER:-http://host.docker.internal:19180/realms/aihub}"
      export AHUB_TEST_OIDC_CLIENT_ID="${AHUB_TEST_OIDC_CLIENT_ID:-aihub-test}"
      export AHUB_TEST_OIDC_CLIENT_SECRET="${AHUB_TEST_OIDC_CLIENT_SECRET:-aihub-test-oidc-secret}"
      export AHUB_TEST_OIDC_PROVISION=true
      export AHUB_TEST_SAML_IDP_METADATA_URL="${AHUB_TEST_SAML_IDP_METADATA_URL:-http://host.docker.internal:19180/realms/aihub/protocol/saml/descriptor}"
      export AHUB_TEST_SAML_PROVISION=true
    fi
  done
  mkdir -p "${ROOT}/.aihub-test"
  printf '%s\n' "$@" > "${ROOT}/.aihub-test/last_profiles"
}

http_ok() {
  local url="$1"
  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$url" 2>/dev/null || echo 000)"
  [[ "$code" =~ ^(200|201|204|301|302|307|308)$ ]]
}

http_ok_auth() {
  local url="$1"
  local token="$2"
  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 \
    -H "Authorization: Bearer ${token}" "$url" 2>/dev/null || echo 000)"
  [[ "$code" == "200" ]]
}

wait_url() {
  local name="$1"
  local url="$2"
  local deadline=$((SECONDS + WAIT_TIMEOUT_SEC))
  echo "Waiting for ${name}: ${url}"
  while (( SECONDS < deadline )); do
    if http_ok "$url"; then
      echo "  ${name} ready"
      return 0
    fi
    sleep 3
  done
  echo "ERROR: timed out waiting for ${name} (${url}) after ${WAIT_TIMEOUT_SEC}s" >&2
  compose ps >&2 || true
  compose logs --tail=80 "$name" >&2 || true
  return 1
}

cmd_up() {
  set_profiles "$@"
  export_for_profiles "${PROFILES[@]}"
  echo "Starting aihub-test with profiles: ${PROFILES[*]}"
  echo "  EDITION=${AHUB_TEST_EDITION} TENANT_ISOLATION=${AHUB_TEST_TENANT_ISOLATION} METRICS=${AHUB_TEST_METRICS_ENABLED}"
  # shellcheck disable=SC2046,SC2086
  if [[ "${AIHUB_SKIP_BUILD:-}" == "1" ]]; then
    echo "  AIHUB_SKIP_BUILD=1 — using pre-built images (no --build)"
    echo "  API_IMAGE=${AIHUB_TEST_API_IMAGE:-aihub-test-api}"
    echo "  FRONTEND_IMAGE=${AIHUB_TEST_FRONTEND_IMAGE:-aihub-test-frontend}"
    compose $(profile_args "${PROFILES[@]}") up -d
  else
    compose $(profile_args "${PROFILES[@]}") up -d --build
  fi
  echo "Stack started. Run: ./scripts/test_stack.sh wait ${PROFILES[*]}"
}

cmd_down() {
  echo "Tearing down aihub-test (removing volumes)…"
  compose --profile core --profile idp --profile mail --profile mlflow --profile metrics \
    down -v --remove-orphans
  rm -f "${ROOT}/.aihub-test/last_profiles"
  echo "Down complete."
}

cmd_wait() {
  if [[ $# -gt 0 ]]; then
    set_profiles "$@"
  else
    load_last_profiles
  fi
  echo "Waiting for stack health (timeout ${WAIT_TIMEOUT_SEC}s)…"
  wait_url "api" "${API_URL}/api/health/ready"
  wait_url "frontend" "${UI_URL}/"
  local p
  for p in "${PROFILES[@]}"; do
    case "$p" in
      idp)
        local deadline=$((SECONDS + WAIT_TIMEOUT_SEC))
        echo "Waiting for keycloak: ${KEYCLOAK_URL}/realms/aihub"
        while (( SECONDS < deadline )); do
          if http_ok "${KEYCLOAK_URL}/realms/aihub"; then
            echo "  keycloak realm ready"
            break
          fi
          if (( SECONDS + 3 >= deadline )); then
            echo "ERROR: timed out waiting for Keycloak realm aihub" >&2
            compose logs --tail=80 keycloak >&2 || true
            return 1
          fi
          sleep 3
        done
        ;;
      mail)
        wait_url "mail" "${MAILHOG_URL}/api/v2/messages"
        ;;
      mlflow)
        wait_url "mlflow" "${MLFLOW_URL}/health"
        ;;
      metrics)
        echo "Waiting for metrics: ${API_URL}/metrics"
        local mdeadline=$((SECONDS + WAIT_TIMEOUT_SEC))
        while (( SECONDS < mdeadline )); do
          if http_ok_auth "${API_URL}/metrics" "$METRICS_TOKEN"; then
            echo "  metrics ready"
            break
          fi
          if (( SECONDS + 3 >= mdeadline )); then
            echo "ERROR: timed out waiting for /metrics with bearer token" >&2
            return 1
          fi
          sleep 3
        done
        ;;
    esac
  done
  echo "All requested dependencies are healthy."
}

cmd_logs() {
  if [[ $# -gt 0 ]]; then
    compose logs -f "$@"
  else
    compose logs -f --tail=100
  fi
}

cmd_reset() {
  load_last_profiles
  local saved=("${PROFILES[@]}")
  cmd_down
  cmd_up "${saved[@]}"
  cmd_wait "${saved[@]}"
}

main() {
  local cmd="${1:-}"
  shift || true
  case "$cmd" in
    up) cmd_up "$@" ;;
    down) cmd_down ;;
    wait) cmd_wait "$@" ;;
    logs) cmd_logs "$@" ;;
    reset) cmd_reset ;;
    -h|--help|help|"") usage; [[ -n "$cmd" ]] || exit 1 ;;
    *) echo "Unknown command: $cmd" >&2; usage; exit 1 ;;
  esac
}

main "$@"
