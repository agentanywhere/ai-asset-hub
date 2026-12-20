# Deploy with Helm

**Goal:** install the Hub on Kubernetes with the chart in
`deploy/helm/ai-asset-hub` (chart version 0.4.0), with a signing key that
survives restarts, and know what the chart sets up and what it leaves to you.

**Prerequisites:** Kubernetes 1.26 or later, Helm 3, `openssl`, and the two
application images built from this repository and pushed to a registry your
cluster can pull from. No images are published; the registry and repository
defaults in `deploy/helm/ai-asset-hub/values.yaml` are placeholders. Build as in
[Run with Docker Compose](run-with-docker-compose.md#production), and build the
frontend image with the `NEXT_PUBLIC_API_URL` it will use (see step 4).

Every value is listed in the [Helm values reference](../reference/helm-values.md).

## Contents

- [What the chart creates](#what-the-chart-creates)
- [1. Generate the secrets](#1-generate-the-secrets)
- [2. Install](#2-install)
- [3. Choose how the signing key is supplied](#3-choose-how-the-signing-key-is-supplied)
- [4. Expose it](#4-expose-it)
- [5. Use external Postgres, S3 or Redis](#5-use-external-postgres-s3-or-redis)
- [6. Upgrade](#6-upgrade)
- [What the chart does not do](#what-the-chart-does-not-do)
- [Check that it worked](#check-that-it-worked)
- [If it did not work](#if-it-did-not-work)

## What the chart creates

| object | from | notes |
|---|---|---|
| API `Deployment` and `Service` (port 8000) | `deploy/helm/ai-asset-hub/templates/api-deployment.yaml`, `deploy/helm/ai-asset-hub/templates/api-service.yaml` | one replica by default; readiness probe `GET /api/health` |
| frontend `Deployment` and `Service` (port 3000) | `deploy/helm/ai-asset-hub/templates/frontend-deployment.yaml`, `deploy/helm/ai-asset-hub/templates/frontend-service.yaml` | readiness probe `GET /` |
| Postgres `StatefulSet` and `Service` | `deploy/helm/ai-asset-hub/templates/postgresql.yaml` | `postgres:16-bookworm`, a 10Gi claim; skipped when `postgresql.enabled=false` |
| object store `StatefulSet` and `Service` | `deploy/helm/ai-asset-hub/templates/seaweedfs.yaml` | SeaweedFS (`chrislusf/seaweedfs`, Apache-2.0), S3 on port 9000, a 20Gi claim; skipped when `minio.enabled=false` |
| Redis `Deployment` and `Service` | `deploy/helm/ai-asset-hub/templates/redis.yaml` | `redis:7-alpine`, no persistence; skipped when `redis.enabled=false` |
| API `Secret` | `deploy/helm/ai-asset-hub/templates/app-secret.yaml` | `SECRET_KEY`, `ADMIN_PASSWORD`, `DATABASE_URL`, `REDIS_URL`, `MINIO_*`, `API_PUBLIC_URL`, `FRONTEND_BASE_URL` |
| signing `Secret` | `deploy/helm/ai-asset-hub/templates/signing-secret.yaml` | only for an inline key; kept on uninstall |
| signing key `PersistentVolumeClaim` | `deploy/helm/ai-asset-hub/templates/signing-pvc.yaml` | only when no key is supplied; kept on uninstall |
| `Ingress` | `deploy/helm/ai-asset-hub/templates/ingress.yaml` | only when `ingress.enabled=true` |

The chart has no usable default for any secret. Values the API's startup guard
would refuse fail at `helm install` instead, with a message naming the value:
a missing `secrets.secretKey`, `secrets.adminPassword`,
`postgresql.auth.password`, `minio.rootUser` or `minio.rootPassword` (the
object store's S3 access key and secret; the `minio` key name is historical); a
user of `minioadmin` or a password shorter than 8 characters; a `*` in
`api.env.corsOrigins` (which defaults to `secrets.frontendBaseUrl`).

The API image runs `alembic upgrade head` and a schema check every time a pod
starts, so migrations apply on install and on every upgrade.

## 1. Generate the secrets

Create the secrets once, in a file you keep and back up. It holds the custody
signing key.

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
chmod 600 hub-secrets.yaml hub_signing_private.pem
```

This is the procedure in the chart's own README.

## 2. Install

Set the image registry, repository and tag in a copy of
`deploy/helm/ai-asset-hub/values.example.yaml`, plus `api.env.adminEmail` and
the two public URLs under `secrets`. Then install; the same command upgrades:

```bash
helm upgrade --install hub ./deploy/helm/ai-asset-hub \
  --namespace aihub --create-namespace \
  -f deploy/helm/ai-asset-hub/values.example.yaml -f hub-secrets.yaml
```

The administrator password is `secrets.adminPassword` in `hub-secrets.yaml`.

## 3. Choose how the signing key is supplied

Receipts are signed with an Ed25519 key that must be the same on every API pod
and must survive restarts. The chart offers three options:

| option | values | replicas |
|---|---|---|
| a Secret you manage (recommended for production) | `signing.existingSecret`, naming a Secret with `HUB_SIGNING_KEY_B64URL`, `HUB_PUBLIC_KEY_B64URL` and optionally `HUB_SIGNING_KID` | any |
| inline values, as in step 1 | `signing.privateKeyB64url`, `signing.publicKeyB64url`, `signing.kid`; the chart stores them in its own Secret and keeps it on uninstall | any |
| no key: the API generates one | the key is kept on a PersistentVolumeClaim (`signing.persistence`, kept on uninstall) | one only |

With no key supplied, the chart refuses `api.replicaCount` above 1 and refuses
`signing.persistence.enabled: false`, because pods would sign with different
keys or a new key on each restart. A generated key is also published under a
`hub-dev-` identifier, which `scripts/assert_hub_keys.py` refuses. Supplying
only one of the two inline values fails the install.

## 4. Expose it

For a first look, port-forward:

```bash
kubectl -n aihub port-forward svc/hub-ai-asset-hub-frontend 9000:3000
```

For real use, enable the ingress (`ingress.enabled`, `ingress.className`,
hosts and TLS) and set `secrets.apiPublicUrl` and `secrets.frontendBaseUrl` to
the public HTTPS origin. Then:

- **Ingress path order.** List `/api` before `/` in `ingress.hosts`; the
  default list has `/` first. Add `/.well-known/hub-keys` with `service: api`
  so receipt verifiers reach the key document directly
  ([why](put-behind-a-reverse-proxy.md#1-route-the-paths)).
- **Client addresses.** Set `api.env.trustedProxies` to the ingress
  controller's addresses or pod network (IPs or CIDRs). The API otherwise
  ignores `X-Forwarded-For`, and the per-address login and password-reset
  limits count every client as the ingress controller.
- **Frontend.** `frontend.nextPublicApiUrl` sets `NEXT_PUBLIC_API_URL` in the
  frontend pod; empty means the in-cluster API Service
  (`http://<release>-ai-asset-hub-api:8000`). Next.js fixes its rewrites when
  the image is built, so build the frontend image with the same value.

## 5. Use external Postgres, S3 or Redis

```yaml
postgresql:
  enabled: false
secrets:
  databaseUrl: "postgresql+asyncpg://user:pass@db.example.com:5432/aihub"

minio:
  enabled: false
s3:
  endpoint: s3.example.com      # host[:port], no scheme
  secure: true
  bucket: my-hub-bucket
  existingSecret: hub-s3        # keys MINIO_ACCESS_KEY and MINIO_SECRET_KEY

redis:
  enabled: false
  url: "redis://redis.example.com:6379/0"
```

Instead of `s3.existingSecret` you can set `s3.accessKey` and `s3.secretKey`,
which the chart stores in its own Secret. Redis is required either way: the API
keeps its token revocation list there.

## 6. Upgrade

1. Build and push new images with a new tag.
2. Run the `helm upgrade --install` command from step 2 with the new
   `api.image.tag` and `frontend.image.tag` and the same `hub-secrets.yaml`.
3. Watch the API pod start; its log shows
   `Running database migrations (alembic upgrade head)...`.

When the API keeps a generated key on its volume, the Deployment uses the
`Recreate` strategy, so the old pod stops before the new one starts. Take a
database backup before every upgrade
([Back up, restore and upgrade](../BACKUP-AND-UPGRADE.md)).

## What the chart does not do

- **Most optional API settings have no value.** Only `EDITION`,
  `CORS_ORIGINS`, `ADMIN_EMAIL`, `TRUSTED_PROXIES`, the signing variables and
  the variables in the generated secret reach the API. SMTP, `OPENAI_API_KEY`,
  metrics, webhooks and custody settings need template changes.
- **Plain values for data services.** The bundled Postgres and SeaweedFS receive
  their passwords as plain environment values from the chart values, not from
  a Secret.
- **No backups, network policies, pod security settings beyond the keystore
  `fsGroup`, resource requests, or liveness probes outside the object store.** `api.resources` and
  `frontend.resources` are empty by default.
- **The bundled object store is a single SeaweedFS pod.** One replica, one
  claim, no replication; see [Docker and Compose](../DOCKER.md#tags-and-pinning).
  Charts before this change bundled MinIO, whose data SeaweedFS cannot read:
  see [moving content](../BACKUP-AND-UPGRADE.md#moving-content-from-the-bundled-minio-to-seaweedfs).

## Check that it worked

```bash
kubectl -n aihub get pods
kubectl -n aihub logs deploy/hub-ai-asset-hub-api | tail -20
curl -s https://hub.example.com/api/health/ready
python3 scripts/assert_hub_keys.py \
  --url https://hub.example.com/.well-known/hub-keys --expected-kid hub-prod-2026
```

All pods are `Running` and ready, the API log has no `Refusing to start` line,
the readiness call returns `{"status":"ready","database":"ok"}`, and the key
assertion passes with `hub-` followed by your `signing.kid`.

## If it did not work

| what you see | cause and fix |
|---|---|
| `helm` fails naming a value (`Set minio.rootUser …`, `Set postgresql.auth.password …`) | set it; the chart has no default for secrets |
| `helm` fails: `api.replicaCount > 1 needs a shared signing key` | supply a key (step 3) or run one replica |
| `helm` fails about `postgresql.auth.username` | the name contains a quote, `$`, a backslash or a newline; use a plain identifier |
| `ImagePullBackOff` | the image registry, repository or tag is wrong, or the cluster needs `imagePullSecrets` |
| everyone hits the login rate limit together | set `api.env.trustedProxies` |
| `generated development kid is forbidden` from the key assertion | no key was supplied; see step 3 |

Release names that already contain `ai-asset-hub` change the object names:
the chart then uses the release name alone, so adjust `deploy/…` and `svc/…`
in the commands above.
