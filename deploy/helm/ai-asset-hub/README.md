# ai-asset-hub (Helm)

Deploys **API**, **Next.js frontend**, **PostgreSQL**, **Redis**, and a **SeaweedFS** S3 object store similarly to `docker-compose.prod.yml`. The object store's values keep the historical key name `minio`.

## Versions

The chart `version` in `deploy/helm/ai-asset-hub/Chart.yaml` (0.4.0; `appVersion` 0.3.0), the Python SDK
version in `sdk/python/pyproject.toml` (0.6.0) and the product version in
`VERSION` (0.7.3) are versioned separately. The chart's `appVersion` is not the
image tag; the image tags come from `deploy/helm/ai-asset-hub/values.yaml`.

## Prerequisites

- Kubernetes 1.26+
- Images pushed to a registry your cluster can pull (no images are published yet; the registry and repository defaults in `deploy/helm/ai-asset-hub/values.yaml` are placeholders, so set `api.image.*` and `frontend.image.*` to the images you built and pushed, as in `docker-compose.prod.yml` where `AIHUB_IMAGE_REGISTRY`, `AIHUB_IMAGE_REPOSITORY_API`, `AIHUB_IMAGE_REPOSITORY_FRONTEND` and `AIHUB_IMAGE_TAG` are all required).
- `helm` 3, and `openssl` for the commands below.

The chart has no usable default for any secret. A missing or refused value
fails `helm install` with a message naming it, rather than starting pods the
API's startup guard would stop: `minio.rootUser` must not be `minioadmin`, and
`api.env.corsOrigins` must not contain `*` (it defaults to
`secrets.frontendBaseUrl`).

## Minimal install

Generate the secrets once, into a file you keep (and back up: it holds the
custody signing key):

```bash
b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
openssl genpkey -algorithm ED25519 -out hub_signing_private.pem
cat > hub-secrets.yaml <<YAML
secrets:
  secretKey: "$(openssl rand -hex 32)"
  adminPassword: "$(openssl rand -hex 16)"
postgresql:
  auth:
    password: "$(openssl rand -hex 16)"
minio:
  rootUser: "hub-$(openssl rand -hex 4)"
  rootPassword: "$(openssl rand -hex 24)"
signing:
  kid: "prod-$(date +%Y)"
  privateKeyB64url: "$(openssl pkey -in hub_signing_private.pem -outform DER | b64url)"
  publicKeyB64url: "$(openssl pkey -in hub_signing_private.pem -pubout -outform DER | b64url)"
YAML
```

Set the image values in `deploy/helm/ai-asset-hub/values.example.yaml` to the images you pushed, then
install (the same command upgrades):

```bash
helm upgrade --install hub ./deploy/helm/ai-asset-hub \
  --namespace aihub --create-namespace \
  -f deploy/helm/ai-asset-hub/values.example.yaml -f hub-secrets.yaml
kubectl -n aihub exec deploy/hub-ai-asset-hub-api -- alembic upgrade head
```

The administrator password is `secrets.adminPassword` in `hub-secrets.yaml`.

## Custody signing key

Receipts are signed with an Ed25519 key that must be the same on every API
pod and survive restarts. Supply it in one of two ways:

- `signing.existingSecret`: the name of a Secret you manage, with keys
  `HUB_SIGNING_KEY_B64URL`, `HUB_PUBLIC_KEY_B64URL` and, optionally,
  `HUB_SIGNING_KID`. Recommended for production.
- `signing.privateKeyB64url`, `signing.publicKeyB64url` and `signing.kid`, as in
  the minimal install. The chart stores them in a Secret it keeps on uninstall.

With neither, the API generates a key on first boot and keeps it on a
PersistentVolumeClaim (`signing.persistence`, kept on uninstall). That allows
only one replica: the chart refuses `api.replicaCount` above 1 without a
supplied key, and refuses `signing.persistence.enabled: false` without one,
because each restart would then sign with a new key. A generated key is
published under a `hub-dev-` identifier that `scripts/assert_hub_keys.py`
refuses. See [docs/DOCKER.md](../../../docs/DOCKER.md#generating-a-custody-signing-key).

## Client addresses behind an ingress

The API ignores `X-Forwarded-For` unless the connecting address is listed in
`api.env.trustedProxies` (IPs or CIDRs, for example the ingress controller's
pod network). Without it, the per-IP login and password-reset limits count
every client behind the ingress as one address.

## External database (RDS, etc.)

Set `postgresql.enabled: false` and provide an async DSN:

```yaml
postgresql:
  enabled: false
secrets:
  databaseUrl: "postgresql+asyncpg://user:pass@rds-host:5432/aihub"
```

## External object store (S3)

Set `minio.enabled: false` and point the API at an S3-compatible endpoint:

```yaml
minio:
  enabled: false
s3:
  endpoint: s3.example.com
  secure: true
  bucket: my-hub-bucket
  existingSecret: hub-s3   # keys MINIO_ACCESS_KEY and MINIO_SECRET_KEY
```

## External Redis

Redis is required (the API keeps its token revocation list there). With
`redis.enabled: false`, set `redis.url`.

## Frontend

`frontend.nextPublicApiUrl` sets `NEXT_PUBLIC_API_URL` in the frontend pod,
the address the Next.js server forwards `/api/v1` to. Empty means the in-cluster
API Service. Next.js fixes its rewrites when the image is built, so build the
frontend image with the same `NEXT_PUBLIC_API_URL` build argument
(see docs/DOCKER.md).

## Ingress

Set `ingress.enabled: true` and adjust `ingress.hosts` in
`deploy/helm/ai-asset-hub/values.yaml`. List **`/api` paths before `/`** so the
API route takes precedence on shared hosts; the default list has `/` first.
Add `/.well-known/hub-keys` with `service: api` so receipt verifiers reach the
key document directly.

The full walkthrough, including what the chart does not configure, is in
[docs/how-to/deploy-with-helm.md](../../../docs/how-to/deploy-with-helm.md);
every value is in [docs/reference/helm-values.md](../../../docs/reference/helm-values.md).

## Upgrades

1. Bump `api.image.tag` / `frontend.image.tag`.
2. `helm upgrade ...`
3. `kubectl exec deploy/<release>-ai-asset-hub-api -- alembic upgrade head`

## See also

- [docs/DOCKER.md](../../../docs/DOCKER.md) for the compose files, environment variables and production settings this chart mirrors
- [docs/TROUBLESHOOTING.md](../../../docs/TROUBLESHOOTING.md) for startup refusals, signing keystore permissions and migration failures
- [Terraform AWS module](../../terraform/modules/ai-asset-hub-aws/README.md) for managed Postgres and S3
