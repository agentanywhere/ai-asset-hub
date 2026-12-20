#!/usr/bin/env bash
# Resolve api + frontend image repository and tag from a Compose file after variable
# interpolation (same as `docker compose config`). Prints four lines:
#   API_IMAGE_NAME, API_IMAGE_TAG, FRONTEND_IMAGE_NAME, FRONTEND_IMAGE_TAG
#
# Do not parse the raw YAML `image:` line with cut(1) on ':' — interpolated
# refs such as registry.host:port/repo:tag contain extra colons and break
# naive splitting.
#
# Usage: ci_resolve_compose_app_images.sh <compose-file> [repo-root]
set -euo pipefail

compose_file="${1:?usage: $0 <compose-file> [repo-root]}"
root="${2:-.}"

cd "$root"
if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required (for docker compose config)" >&2
  exit 1
fi

cfg=$(docker compose -f "$compose_file" config)

api_full=$(printf '%s\n' "$cfg" | awk '
  /^  [a-z0-9_-]+:$/ { svc = $0; sub(/^  /, "", svc); sub(/:$/, "", svc) }
  /^    image:/ && svc == "api" { print $2; exit }
')
fe_full=$(printf '%s\n' "$cfg" | awk '
  /^  [a-z0-9_-]+:$/ { svc = $0; sub(/^  /, "", svc); sub(/:$/, "", svc) }
  /^    image:/ && svc == "frontend" { print $2; exit }
')

if [[ -z "$api_full" || -z "$fe_full" ]]; then
  echo "Could not resolve api/frontend image lines from: docker compose -f \"$compose_file\" config" >&2
  exit 1
fi

# Last ':' separates repository from tag (handles registry.host:port/repo:tag).
api_name="${api_full%:*}"
api_tag="${api_full##*:}"
fe_name="${fe_full%:*}"
fe_tag="${fe_full##*:}"

if [[ -z "$api_name" || -z "$api_tag" || -z "$fe_name" || -z "$fe_tag" ]]; then
  echo "Resolved image refs look invalid (api=$api_full frontend=$fe_full)" >&2
  exit 1
fi

printf '%s\n' "$api_name" "$api_tag" "$fe_name" "$fe_tag"
