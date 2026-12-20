#!/usr/bin/env bash
# Validate production compose env before `docker compose -f docker-compose.prod.yml up`.
# 1) POSTGRES_USER must be a plain Postgres identifier (initdb / CREATE EXTENSION).
# 2) If a local env file exists, refuse unsubstituted $(NAME) placeholders on
#    Hub signing and boolean/enum rows that Settings cannot parse.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${1:-$ROOT/.env}"

get_kv() {
  local key="$1"
  local file="$2"
  [[ -f "$file" ]] || return 1
  local line
  line="$(grep -E "^[[:space:]]*${key}=" "$file" 2>/dev/null | tail -n1 || true)"
  [[ -n "$line" ]] || return 1
  local val="${line#*=}"
  val="${val%%$'\r'}"
  if [[ "$val" =~ ^\".*\"$ ]]; then val="${val#\"}"; val="${val%\"}"; fi
  if [[ "$val" =~ ^\'.*\'$ ]]; then val="${val#\'}"; val="${val%\'}"; fi
  printf '%s' "$val"
}

user="${POSTGRES_USER:-}"
if [[ -z "$user" ]] && [[ -f "$ENV_FILE" ]]; then
  user="$(get_kv POSTGRES_USER "$ENV_FILE" 2>/dev/null || true)"
fi
[[ -z "$user" ]] && user="aihub"

if printf '%s' "$user" | grep -qE '["$'\''\\]|[^[:print:]]'; then
  echo "ERROR: POSTGRES_USER must not contain double-quote, dollar, single-quote, backslash, or non-printable characters." >&2
  echo "       PostgreSQL 16+ rejects these as the extension owner during initdb." >&2
  echo "       Use a plain name such as aihub (letters, digits, underscore)." >&2
  echo "       Checked user from POSTGRES_USER env or file: ${ENV_FILE}" >&2
  exit 1
fi

echo "OK: POSTGRES_USER is valid for PostgreSQL init."

# If a local .env exists, refuse unsubstituted deployment placeholders for Hub
# signing and for boolean/enum rows that Settings cannot parse.
if [[ -f "$ENV_FILE" ]]; then
  bad=0
  while IFS= read -r key; do
    val="$(get_kv "$key" "$ENV_FILE" 2>/dev/null || true)"
    if [[ "$val" =~ ^\$\([A-Z][A-Z0-9_]*\)$ ]]; then
      echo "ERROR: ${ENV_FILE} has an unsubstituted placeholder for ${key}=${val}" >&2
      echo "       Set the deployment value (empty is fine for optional signing keys;" >&2
      echo "       booleans need a real true/false). See docker-compose.prod.env.example." >&2
      bad=1
    fi
  done <<'KEYS'
HUB_SIGNING_KEY_B64URL
HUB_PUBLIC_KEY_B64URL
HUB_SIGNING_KID
DEFAULT_STORAGE_BACKEND
DEFAULT_CUSTODY_MODE
MINIO_SSE_KMS_ENABLED
AZURE_BLOB_CUSTOMER_MANAGED_KEYS_ENABLED
DEMO_MODE
ADMIN_PASSWORD_RESET
KEYS
  if [[ "$bad" -ne 0 ]]; then
    exit 1
  fi
  echo "OK: no unsubstituted placeholders in checked keys of ${ENV_FILE}."
fi

