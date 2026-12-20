# Helm values

Every key in `deploy/helm/ai-asset-hub/values.yaml` (chart version 0.4.0), its
default, and what reads it. `scripts/check_docs.py` fails if a key is missing
from this page. How to use them: [Deploy with Helm](../how-to/deploy-with-helm.md).
A minimal non-secret values file is `deploy/helm/ai-asset-hub/values.example.yaml`.

"Refused at render" means `helm install` fails with a message naming the value,
because the API's startup guard would refuse it.

## Naming

| key | default | used by |
|---|---|---|
| `nameOverride` | `""` | replaces the chart name in object names |
| `fullnameOverride` | `""` | replaces the whole object name prefix |
| `imagePullSecrets` | `[]` | API and frontend deployments |

## API

| key | default | used by |
|---|---|---|
| `api` | | group |
| `api.replicaCount` | `1` | API deployment; more than 1 is refused at render unless a signing key is supplied |
| `api.image` | | group |
| `api.image.registry` | `registry.example.com` (placeholder) | API image reference |
| `api.image.repository` | `your-namespace/ai-asset-hub-api` (placeholder) | API image reference |
| `api.image.tag` | `"0.7.3"` | API image reference; set it to the tag you pushed |
| `api.image.pullPolicy` | `IfNotPresent` | API container |
| `api.resources` | `{}` | API container resources |
| `api.env` | | group |
| `api.env.edition` | `community` | `EDITION` |
| `api.env.corsOrigins` | `""` | `CORS_ORIGINS`; empty means `secrets.frontendBaseUrl`; a `*` is refused at render |
| `api.env.adminEmail` | `admin@localhost` | `ADMIN_EMAIL` |
| `api.env.trustedProxies` | `""` | `TRUSTED_PROXIES`: IPs or CIDRs whose `X-Forwarded-For` the API believes; empty means the header is ignored |

## Frontend

| key | default | used by |
|---|---|---|
| `frontend` | | group |
| `frontend.replicaCount` | `1` | frontend deployment |
| `frontend.image` | | group |
| `frontend.image.registry` | `registry.example.com` (placeholder) | frontend image reference |
| `frontend.image.repository` | `your-namespace/ai-asset-hub-frontend` (placeholder) | frontend image reference |
| `frontend.image.tag` | `"0.7.3"` | frontend image reference |
| `frontend.image.pullPolicy` | `IfNotPresent` | frontend container |
| `frontend.resources` | `{}` | frontend container resources |
| `frontend.nextPublicApiUrl` | `""` | `NEXT_PUBLIC_API_URL` in the frontend pod; empty means the in-cluster API Service. The rewrites themselves are fixed when the image is built |

## Postgres

| key | default | used by |
|---|---|---|
| `postgresql` | | group |
| `postgresql.enabled` | `true` | renders the Postgres StatefulSet and builds `DATABASE_URL` from it |
| `postgresql.image` | `postgres:16-bookworm` | Postgres container |
| `postgresql.storage` | `10Gi` | volume claim size |
| `postgresql.auth` | | group |
| `postgresql.auth.username` | `aihub` | `POSTGRES_USER`; must not contain `"`, `$`, `'`, a backslash or a newline |
| `postgresql.auth.password` | `""` | `POSTGRES_PASSWORD` and `DATABASE_URL`; required when `postgresql.enabled` |
| `postgresql.auth.database` | `aihub` | `POSTGRES_DB` and `DATABASE_URL` |

## Redis

| key | default | used by |
|---|---|---|
| `redis` | | group |
| `redis.enabled` | `true` | renders the Redis deployment and points `REDIS_URL` at it |
| `redis.image` | `redis:7-alpine` | Redis container |
| `redis.url` | `""` | `REDIS_URL` when `redis.enabled` is false; required then, because the API keeps its token revocation list in Redis |

## Bundled object store (SeaweedFS)

| key | default | used by |
|---|---|---|
| `minio` | | group; the name is historical, it configures the bundled SeaweedFS |
| `minio.enabled` | `true` | renders the object-store StatefulSet; when false, `s3.*` is used |
| `minio.image` | `chrislusf/seaweedfs:4.48` | object-store container (SeaweedFS, Apache-2.0), see [Docker and Compose](../DOCKER.md#tags-and-pinning) |
| `minio.storage` | `20Gi` | volume claim size |
| `minio.rootUser` | `""` | S3 access key of the store (`AWS_ACCESS_KEY_ID`) and `MINIO_ACCESS_KEY`; required, and `minioadmin` is refused at render |
| `minio.rootPassword` | `""` | S3 secret key of the store (`AWS_SECRET_ACCESS_KEY`) and `MINIO_SECRET_KEY`; required, at least 8 characters, not `minioadmin` |
| `minio.bucket` | `aihub` | `MINIO_BUCKET` |

## External S3

Used when `minio.enabled` is false.

| key | default | used by |
|---|---|---|
| `s3` | | group |
| `s3.endpoint` | `""` | `MINIO_ENDPOINT`, host and optional port without a scheme; required unless `filesystemStorage.enabled` |
| `s3.secure` | `true` | `MINIO_SECURE` |
| `s3.bucket` | `aihub` | `MINIO_BUCKET` |
| `s3.existingSecret` | `""` | a Secret with keys `MINIO_ACCESS_KEY` and `MINIO_SECRET_KEY` |
| `s3.accessKey` | `""` | `MINIO_ACCESS_KEY` stored in the chart's Secret, when no `s3.existingSecret` |
| `s3.secretKey` | `""` | `MINIO_SECRET_KEY` stored in the chart's Secret, when no `s3.existingSecret` |

## Filesystem storage

Opt-in: content on a volume instead of an object store. See
[Run without an object store](../how-to/run-without-an-object-store.md).

| key | default | used by |
|---|---|---|
| `filesystemStorage` | | group |
| `filesystemStorage.enabled` | `false` | sets `DEFAULT_STORAGE_BACKEND=filesystem` and `FILESYSTEM_ROOT`, adds a ReadWriteOnce PersistentVolumeClaim `<release>-ai-asset-hub-objects` kept on uninstall, uses the `Recreate` strategy and `fsGroup: 10001`, and points the API readiness probe at `/api/health/ready`; `api.replicaCount` above 1 is refused at render. Set `minio.enabled: false` too unless you want the bundled store running |
| `filesystemStorage.mountPath` | `/app/data/objects` | `FILESYSTEM_ROOT`; must be absolute and not `/` |
| `filesystemStorage.size` | `20Gi` | claim size |
| `filesystemStorage.storageClassName` | `""` | claim storage class; must give a ReadWriteOnce block or local volume, not NFS |
| `filesystemStorage.minFreeBytes` | `536870912` | `FILESYSTEM_MIN_FREE_BYTES` |

## Custody signing key

| key | default | used by |
|---|---|---|
| `signing` | | group |
| `signing.existingSecret` | `""` | a Secret with `HUB_SIGNING_KEY_B64URL`, `HUB_PUBLIC_KEY_B64URL` and optionally `HUB_SIGNING_KID`, passed to the API |
| `signing.privateKeyB64url` | `""` | `HUB_SIGNING_KEY_B64URL`, stored in a chart Secret kept on uninstall; needs `signing.publicKeyB64url` too |
| `signing.publicKeyB64url` | `""` | `HUB_PUBLIC_KEY_B64URL` |
| `signing.kid` | `""` | `HUB_SIGNING_KID`; published as `hub-<kid>` |
| `signing.persistence` | | group; used only when no key is supplied |
| `signing.persistence.enabled` | `true` | a PersistentVolumeClaim at `/app/.aihub` for the generated key, kept on uninstall; `false` without a key is refused at render |
| `signing.persistence.size` | `16Mi` | claim size |
| `signing.persistence.storageClassName` | `""` | claim storage class |

## Secrets

These go into the API's Secret.

| key | default | used by |
|---|---|---|
| `secrets` | | group |
| `secrets.secretKey` | `""` | `SECRET_KEY`; required |
| `secrets.adminPassword` | `""` | `ADMIN_PASSWORD`; required |
| `secrets.apiPublicUrl` | `http://localhost:9001` | `API_PUBLIC_URL` |
| `secrets.frontendBaseUrl` | `http://localhost:9000` | `FRONTEND_BASE_URL`, and the default for `api.env.corsOrigins` |
| `secrets.databaseUrl` | `""` | `DATABASE_URL` when `postgresql.enabled=false`; required then |

## Ingress

| key | default | used by |
|---|---|---|
| `ingress` | | group |
| `ingress.enabled` | `false` | renders the Ingress |
| `ingress.className` | `""` | `ingressClassName` when set |
| `ingress.annotations` | `{}` | Ingress annotations |
| `ingress.hosts` | one host, `hub.example.com`, with `/` to `frontend` and `/api` to `api` | rules; each path has `path`, `pathType` and `service` (`api`, or anything else for the frontend) |
| `ingress.tls` | `[]` | TLS entries with `hosts` and `secretName` |
