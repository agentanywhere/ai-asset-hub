#!/usr/bin/env bash
# Build an offline tarball: compose file + saved Docker images for docker-compose.prod.yml.
# Usage: ./scripts/build_airgap_bundle.sh [TAG]
# TAG is the first argument, or AIHUB_IMAGE_TAG. There is no compose default.
# Also required: AIHUB_IMAGE_REGISTRY, AIHUB_IMAGE_REPOSITORY_API,
# AIHUB_IMAGE_REPOSITORY_FRONTEND (same names as docker-compose.prod.yml).
set -euo pipefail

TAG="${1:-${AIHUB_IMAGE_TAG:-}}"
if [[ -z "$TAG" ]]; then
  echo "Usage: $0 <TAG>  (or set AIHUB_IMAGE_TAG)" >&2
  echo "Also set AIHUB_IMAGE_REGISTRY, AIHUB_IMAGE_REPOSITORY_API and AIHUB_IMAGE_REPOSITORY_FRONTEND." >&2
  exit 1
fi
: "${AIHUB_IMAGE_REGISTRY:?Set AIHUB_IMAGE_REGISTRY to your container registry hostname}"
: "${AIHUB_IMAGE_REPOSITORY_API:?Set AIHUB_IMAGE_REPOSITORY_API to the API image repository, including namespace}"
: "${AIHUB_IMAGE_REPOSITORY_FRONTEND:?Set AIHUB_IMAGE_REPOSITORY_FRONTEND to the frontend image repository, including namespace}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUNDLE_DIR="$ROOT/dist/airgap/bundle"
ARCHIVE="$ROOT/dist/airgap/ai-asset-hub-airgap-${TAG}.tgz"

mkdir -p "$BUNDLE_DIR/images"
export AIHUB_IMAGE_TAG="$TAG"
export AIHUB_IMAGE_REGISTRY AIHUB_IMAGE_REPOSITORY_API AIHUB_IMAGE_REPOSITORY_FRONTEND
cd "$ROOT"

echo "Building / refreshing images (compose build; pull base layers if online)..."
docker compose -f docker-compose.prod.yml build

mapfile -t IMAGES < <(docker compose -f docker-compose.prod.yml config --images | sort -u)
if [[ ${#IMAGES[@]} -eq 0 ]]; then
  echo "No images resolved from compose; check docker-compose.prod.yml" >&2
  exit 1
fi

for img in "${IMAGES[@]}"; do
  safe=$(echo "$img" | sed 's/[^A-Za-z0-9._-]/_/g')
  out="$BUNDLE_DIR/images/${safe}.tar"
  echo "Saving $img -> $(basename "$out")"
  docker save -o "$out" "$img"
done

cp docker-compose.prod.yml "$BUNDLE_DIR/"
if [[ -f backend/.env.example ]]; then
  cp backend/.env.example "$BUNDLE_DIR/backend.env.example"
fi

cat > "$BUNDLE_DIR/README.txt" <<EOF
AI Asset Hub — air-gapped bundle (image tag ${TAG})

1. Load images:   for f in images/*.tar; do docker load -i "\$f"; done
2. Copy backend.env.example to .env beside docker-compose.prod.yml and edit secrets.
3. export AIHUB_IMAGE_REGISTRY, AIHUB_IMAGE_REPOSITORY_API,
   AIHUB_IMAGE_REPOSITORY_FRONTEND and AIHUB_IMAGE_TAG=${TAG}
   to the same values used to build this bundle.
4. docker compose -f docker-compose.prod.yml up -d
5. docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head

See docs/DOCKER.md for the production compose file, image pinning and environment.
EOF

mkdir -p "$(dirname "$ARCHIVE")"
rm -f "$ARCHIVE"
tar -czf "$ARCHIVE" -C "$(dirname "$BUNDLE_DIR")" "$(basename "$BUNDLE_DIR")"
echo "Wrote $ARCHIVE"
