#!/usr/bin/env bash
set -euo pipefail

: "${AHUB_BASE_URL:?Set AHUB_BASE_URL}"
: "${AHUB_EXPECTED_KID:?Set AHUB_EXPECTED_KID}"

edition="$(curl --fail --silent --show-error "${AHUB_BASE_URL}/api/v1/edition")"
python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["edition"] == "community"' <<<"$edition"

python3 scripts/assert_hub_keys.py \
  --url "${AHUB_BASE_URL}/.well-known/hub-keys" \
  --expected-kid "${AHUB_EXPECTED_KID}"
