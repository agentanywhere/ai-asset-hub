#!/usr/bin/env bash
# Register a model in AI Asset Hub from a CI/CD pipeline.
# Requires: AHUB_BASE_URL, AHUB_API_KEY (or pass as args).
# Usage: ./register-model.sh [model-name] [version]
# Example: ./register-model.sh "fraud-model" "1.2.0"

set -e

NAME="${1:-ci-model-$(date +%Y%m%d-%H%M)}"
VERSION="${2:-1.0}"
BASE_URL="${AHUB_BASE_URL:-http://localhost:9001}"
API_KEY="${AHUB_API_KEY:-}"

if [ -z "$API_KEY" ]; then
  echo "Set AHUB_API_KEY (e.g. from your CI secrets)." >&2
  exit 1
fi

echo "Registering model '$NAME' version '$VERSION' at $BASE_URL"
curl -s -X POST "${BASE_URL}/api/v1/models" \
  -H "X-API-Key: ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d "{
    \"name\": \"${NAME}\",
    \"description\": \"Registered from CI/CD\",
    \"owner\": \"pipeline\",
    \"tags\": [\"ci\", \"automated\"],
    \"initial_version\": {
      \"version\": \"${VERSION}\",
      \"framework\": \"pytorch\",
      \"task\": \"classification\"
    }
  }" | jq . 2>/dev/null || cat

echo ""
echo "Done. List models with: ahub model list --query \"${NAME}\""
