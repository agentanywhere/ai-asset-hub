# API tour

A guided walk through the HTTP API by resource. Every route, parameter and
body field below was read from the routers in `backend/app/api/` and
`backend/app/main.py`. Response bodies are illustrative and shortened. For the
complete, generated list of every operation see the
[API reference](../API-REFERENCE.md); a running Hub also serves interactive
documentation at `/api/docs` and the schema at `/openapi.json`.

## Contents

- [Conventions](#conventions)
- [Public endpoints](#public-endpoints)
- [Authentication and users](#authentication-and-users)
- [Assets](#assets)
- [Versions and lifecycle](#versions-and-lifecycle)
- [Content](#content)
- [Family-specific routes](#family-specific-routes)
- [Lineage](#lineage)
- [Audit](#audit)
- [Search, discovery and analytics](#search-discovery-and-analytics)
- [Administration](#administration)
- [Commercial operations](#commercial-operations)

## Conventions

- **Base path.** Versioned routes live under `/api/v1` (`API_V1_PREFIX`).
  The examples use `HUB=http://localhost:9001`.
- **Authentication.** Send `Authorization: Bearer <token>` or
  `X-API-Key: <key>`. The browser uses the `auth_token` cookie that login sets.
  Which role may call what is in [Roles and permissions](roles-and-permissions.md).
- **Lists** return a page envelope and accept `skip` (default 0) and `limit`
  (default 50; at most 200 on asset lists):

  ```json
  {"items": [], "total": 0, "skip": 0, "limit": 50}
  ```

  `?envelope=false` returns a bare list; it is deprecated and logged.
- **Errors** from the catalogue routes use a problem body inside FastAPI's
  `detail`:

  ```json
  {"detail": {"detail": "Version not found", "code": "version.not_found"}}
  ```

  Some routes return a plain string `detail`. All codes are in
  [Errors and status codes](errors.md).
- **Edition.** Every response carries `X-AIHub-Edition: community` (or
  `enterprise`).

## Public endpoints

No credentials needed.

| route | returns |
|---|---|
| `GET /api/health` | `{"status": "ok", "service": "ai-hub-api", "version": …, "edition": …, "timestamp": …}`; does not touch the database |
| `GET /api/health/ready` | `{"status": "ready", "database": "ok"}`, or HTTP 503 `database_unavailable`; checks only Postgres |
| `GET /api/v1/edition` | `edition`, `version`, `tenant_isolation_mode`, `smtp_configured`, `frontend_base_url`, `login_branding`, `demo_credentials` |
| `GET /.well-known/hub-keys` | the custody key document; HTTP 503 `key-load-failed` if the key cannot be loaded |
| `GET /openapi.json`, `/api/docs`, `/api/redoc` | the OpenAPI schema and its viewers |
| `GET /metrics` | Prometheus metrics, only when `PROMETHEUS_METRICS_ENABLED=true`, and only with `Authorization: Bearer $METRICS_TOKEN` |

```sh
curl -s "$HUB/.well-known/hub-keys"
```

```json
{"spec": "hub-keys/1", "issuer": "http://localhost:9000",
 "keys": [{"kid": "hub-dev-3f2a…", "algorithm": "ed25519", "publicKeyB64Url": "…", "publicKeyPem": "-----BEGIN PUBLIC KEY-----…", "dev": true}]}
```

`demo_credentials` is `null` unless `DEMO_MODE=true` on a deployment whose
public URLs are loopback addresses.

## Authentication and users

| route | body | notes |
|---|---|---|
| `POST /api/v1/auth/login` | form fields `username`, `password` | returns `{"access_token": …, "token_type": "bearer"}` and sets the `auth_token` cookie |
| `POST /api/v1/auth/logout` | none | revokes the presented token; `{"status": "ok"}` |
| `GET /api/v1/auth/me` | | the signed-in user |
| `POST /api/v1/auth/change-password` | `{"current_password", "new_password"}` (8 to 256 characters) | revokes every earlier token for the account and returns `{"status": "ok", "access_token": …, "token_type": "bearer"}`; HTTP 503 if Redis cannot record the revocation |
| `POST /api/v1/auth/forgot-password` | `{"email"}` | always `{"status": "ok"}` |
| `POST /api/v1/auth/reset-password` | `{"token", "new_password"}` | ends every session of the account; HTTP 400 `Invalid or expired reset link` |
| `POST /api/v1/auth/register` | `{"email", "password", "full_name", "role"}` | admin; HTTP 201 |
| `GET /api/v1/auth/users` | | admin |
| `GET`, `POST /api/v1/auth/api-keys`; `DELETE /api/v1/auth/api-keys/{key_id}` | `{"name"}` on create | admin; the plaintext `key` is returned once |

```sh
TOKEN=$(curl -s -X POST "$HUB/api/v1/auth/login" -d username=admin@localhost -d password=admin-change-me \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
```

Task guide: [Configure authentication and API keys](../how-to/configure-authentication.md).

## Assets

Seven families share one router factory (`backend/app/api/_asset_router.py`),
so these routes behave the same for each. `{family}` is one of `models`,
`datasets`, `prompts`, `applications`, `tools`, `artifacts`, `modules`.

| route | does |
|---|---|
| `GET /api/v1/{family}` | list; filters `q` (name or description), `tag`, `owner`, `status`, `archived`, `data_sensitivity`, `export_controlled`, `project_id`; `sort` is `created_at`, `name` or `updated_at`; `order` is `asc` or `desc` |
| `POST /api/v1/{family}` | create; only `name` is required |
| `GET /api/v1/{family}/{id}` | read, including `versions` |
| `PATCH /api/v1/{family}/{id}` | update |
| `DELETE /api/v1/{family}/{id}?reason=…` | archive; HTTP 409 `asset.already_archived` the second time |
| `POST /api/v1/{family}/{id}/restore` | un-archive; HTTP 409 `asset.not_archived` if it is not archived |
| `DELETE /api/v1/{family}/{id}/purge` | permanent removal; admin only |

```sh
curl -s -X POST "$HUB/api/v1/models" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name": "fraud-scorer", "owner": "risk", "license": "apache-2.0", "tags": ["production"]}'
```

```json
{"id": "9e41…", "name": "fraud-scorer", "owner": "risk", "license": "apache-2.0", "tags": ["production"],
 "approval_status": "approved", "archived_at": null, "is_public": false, "versions": [], "created_at": "…"}
```

Create bodies forbid unknown fields (HTTP 422). A duplicate name is HTTP 400
`asset.name_taken`. Model creation also accepts `model_card`, `data_sensitivity`,
`export_controlled`, `jurisdiction` (two letters), `data_residency_region`,
`sovereignty_class` and an `initial_version`; `is_public` is kept only for a
platform administrator and silently dropped for anyone else. A `project_id`
on a Community write is refused with HTTP 400 `project_id requires enterprise edition`.

## Versions and lifecycle

| route | does |
|---|---|
| `GET /api/v1/{family}/{id}/versions` | list, newest first |
| `POST /api/v1/{family}/{id}/versions` | create; `version` is required and must be unique for the asset (HTTP 400 `version.duplicate`) |
| `GET /api/v1/{family}/{id}/versions/{version_id}` | read |
| `PATCH /api/v1/{family}/{id}/versions/{version_id}` | update; after `draft`, only `changelog` and `metadata` may change |
| `DELETE /api/v1/{family}/{id}/versions/{version_id}` | delete a `draft` version and its stored object |
| `POST /api/v1/{family}/{id}/versions/{version_id}/lifecycle` | `{"status": "published"}` |

Lifecycle edges are `draft → published`, `published → deprecated`,
`deprecated → published` and `deprecated → retired`. Anything else is HTTP 409
`lifecycle.forbidden`.

```sh
curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"version": "1.0.0", "framework": "pytorch", "task": "classification"}'
curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/lifecycle" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"status": "published"}'
```

A version read includes `content_kind`, `storage_path`, `external_uri`,
`artifact_id`, `checksum_sha256`, `checksum_verified_at`, `file_size`,
`content_type`, `lifecycle_status` and `metadata`. The version string itself
can never change (HTTP 409 `version.string_immutable`), and content fields
change only through the content routes (HTTP 409
`version.content_fields_use_content_routes`).

Modules use their own version routes: see [modules](#modules).

## Content

Every family except prompts has these routes under
`/api/v1/{family}/{id}/versions/{version_id}/content`. Prompt text is set from
`template` when the prompt version is created.

| route | body | result |
|---|---|---|
| `POST …/upload?replace=false` | multipart field `file` | `content_kind: "uploaded"` with `checksum_sha256`, `file_size` |
| `POST …/presign-upload?filename=blob.bin&replace=false` | none | `{"upload_url", "object_key", "expires_seconds"}` |
| `POST …/commit` | `{"object_key", "checksum_sha256", "content_type", "expected_size"}` | records a presigned upload after it lands |
| `POST …/external-uri?replace=false` | `{"uri", "checksum_sha256", "size_bytes", "custody_mode"}` | a pointer, or custody ingest; see below |
| `POST …/endpoint?replace=false` | `{"url", "environment"}` | `content_kind: "endpoint"` |
| `POST …/inline?replace=false` | `{"text"}` | `content_kind: "inline"` |
| `POST …/artifact-ref?replace=false` | `{"artifact_id"}` | `content_kind: "artifact_ref"` |
| `POST …/verify` | none | `{"ok", "content_kind", "detail", "checksum_sha256", "checksum_match", …}` |
| `GET …/download` | optional `Range` header | the bytes, with `X-Checksum-SHA256` and `Accept-Ranges: bytes` |
| `GET …/download-url` | none | `{"url"}`, a presigned download URL |
| `DELETE …/content` | none | detaches the content and deletes the stored object |

Attaching to a version that already has content is HTTP 409 `content.conflict`
unless you pass `replace=true`.

```sh
curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/upload" \
  -H "Authorization: Bearer $TOKEN" -F "file=@model.bin"
curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/verify" \
  -H "Authorization: Bearer $TOKEN"
```

```json
{"ok": true, "content_kind": "uploaded", "detail": "…", "checksum_sha256": "38a2…", "checksum_match": true}
```

**External URIs and custody.** The allowed URI schemes depend on the family:

| family | schemes |
|---|---|
| models | `s3`, `gs`, `abfss`, `https`, `http`, `mlflow`, `hf`, `oci` |
| datasets | `s3`, `gs`, `abfss`, `https`, `http`, `hf`, `oci` |
| modules | `s3`, `https`, `http`, `oci` |
| artifacts | `s3`, `gs`, `https`, `http` |
| applications, tools | `https`, `http` |

`file` is added for models, datasets, prompts, modules and artefacts when
`CONTENT_ALLOW_FILE_URI=true`. `http` and `https` URIs pass the outbound URL
guard. `custody_mode` (`custody`, `reference` or `tiered`) decides whether the
Hub fetches the bytes; when it does, the request downloads, hashes, stores and
signs before it returns, and failures are `custody.retrieval_failed` (502) or
`custody.checksum_mismatch` (422). See
[Custody and receipts](../explanation/custody-and-receipts.md).

## Family-specific routes

### Prompts

`POST /api/v1/prompts/{id}/preview` with `{"variables": {"industry": "retail"}, "version": "1.0"}`
renders `{{ name }}` placeholders and returns `{"rendered", "version_used"}`.
`version` defaults to the latest.

### Artifacts

Two routes from before versioning remain: `POST /api/v1/artifacts/{id}/upload`
and `GET /api/v1/artifacts/{id}/download-url`.

### Modules

Modules have an approval gate.

| route | role | does |
|---|---|---|
| `POST /api/v1/modules/{id}/versions` | editor, admin | publish a version with `version`, `changelog`, `compatibility`, `dependencies`, `sbom_json`, `signature_b64`, `signing_key_id`; it starts at `publish_status: "pending_approval"` |
| `POST /api/v1/modules/{id}/versions/{vid}/upload` | editor, admin | upload the package (at most 200 MiB) |
| `POST /api/v1/modules/{id}/versions/{vid}/approve` | admin | needs an uploaded package; sets `approved` and lifecycle `published` |
| `POST /api/v1/modules/{id}/versions/{vid}/reject` | admin | `{"reason"}`; sets `rejected` and lifecycle `retired` |
| `GET /api/v1/modules/approvals/pending` | admin | versions waiting for a decision |
| `GET /api/v1/modules/{id}/versions/{vid}/download-url` | any | only for approved versions |
| `PATCH /api/v1/modules/{id}/versions/{vid}/supply-chain` | editor, admin | update SBOM and signature fields |
| `POST /api/v1/modules/{id}/versions/{vid}/verify-signature` | any | `{"algorithm": "ed25519", "public_key_pem"}`; returns `{"valid", "message", "detail"}` |
| `GET /api/v1/modules/audit/events` | admin | the module event stream |

A change to the package resets approval to `pending_approval` and the lifecycle
to `draft`. Downloading an unapproved version is HTTP 403 `module.not_approved`.
A module version cannot
reach `published` through the lifecycle route until it is approved (HTTP 409
`module.approval_required`).

## Lineage

| route | role | does |
|---|---|---|
| `POST /api/v1/lineage/edges` | editor, admin | `{"from_asset_type", "from_asset_id", "to_asset_type", "to_asset_id", "relation"}`, all required |
| `DELETE /api/v1/lineage/edges/{edge_id}` | editor, admin | remove an edge |
| `GET /api/v1/lineage/neighbors?asset_type=model&asset_id=…` | any | `{"asset_type", "asset_id", "parents": [...], "children": [...]}` |

`GET /api/v1/lineage/graph` (the whole graph) is Commercial.

## Audit

`GET /api/v1/audit/events` (admin) filters on `action`, `resource_type`,
`actor_user_id`, `since`, `until` (ISO 8601) and `limit` (default 200, at most
1000), newest first. Each event has `id`, `actor_user_id`, `action`,
`resource_type`, `resource_id`, `details` and `created_at`. Action names are
listed in [Audit events](audit-events.md). Export and pruning are Commercial.

## Search, discovery and analytics

| route | does |
|---|---|
| `GET /api/v1/search` | one search across families: `q`, `asset_type`, `owner`, `tag`, `task`, `framework`, `license`, `status`, `data_sensitivity`, `export_controlled`, `content_kind`, `semantic`, `limit` (at most 100); returns a list of `{asset_type, id, name, description, owner, tags, has_content, content_kind}` |
| `GET`, `POST /api/v1/saved-searches`; `GET`, `DELETE /api/v1/saved-searches/{id}` | your saved searches; create with `{"name", "params"}` |
| `GET /api/v1/discovery/recent`, `/trending`, `/for-you`, `/featured` | browse lists |
| `GET /api/v1/discovery/recommendations?asset_type=…&asset_id=…` | tag-overlap recommendations; `scope=cross_org` is Commercial |
| `POST /api/v1/discovery/featured`, `DELETE /api/v1/discovery/featured/{pin_id}` | admin: pin or unpin a featured asset |
| `POST /api/v1/discovery/assist` | discovery assistant |
| `GET /api/v1/analytics/events`, `/analytics/top-assets` | admin: usage analytics |
| `GET /api/v1/analytics/org-dashboard` | usage summary |
| `GET /api/v1/dashboard/stats` | catalogue counts per family |
| `POST /api/v1/embed/backfill` | admin: generate embeddings for existing assets (needs `OPENAI_API_KEY`) |

`semantic=true` uses embeddings only when `OPENAI_API_KEY` is set; otherwise
search is keyword-only.

## Administration

| route | role | does |
|---|---|---|
| `GET /api/v1/admin/archived` | admin | every archived asset, grouped by family |
| `POST /api/v1/demo/seed` | admin | plant the evaluation catalogue (idempotent by name) |

## Commercial operations

89 operations are present in the schema and answer HTTP 403 in Community:

```sh
curl -i -s "$HUB/api/v1/enterprise/organizations"
```

```text
HTTP/1.1 403 Forbidden
x-aihub-edition: community

{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}
```

The full list is generated into [Editions](../EDITIONS.md#commercial-operations-89).
