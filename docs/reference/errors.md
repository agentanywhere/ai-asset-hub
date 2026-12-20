# Errors and status codes

What the API returns when it refuses a request. Every code below was collected
from `raise_problem` and `HTTPException` calls in `backend/app/`.

## Response shapes

| shape | when | example |
|---|---|---|
| problem | catalogue, version, content, custody and lifecycle refusals (`backend/app/api/errors.py`) | `{"detail": {"detail": "Version not found", "code": "version.not_found"}}`, with `"field"` when one input is at fault |
| plain | most other refusals | `{"detail": "Insufficient permissions"}` |
| validation | a body or query parameter fails its schema | HTTP 422, `{"detail": [{"loc": […], "msg": "…", "type": "…"}]}` |
| edition | a Commercial operation on Community | HTTP 403, `{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}` |
| rate limit | a limit is exceeded | HTTP 429, `Retry-After` header, `{"detail": {"code": "rate_limit.exceeded", "message": "Too many attempts. Try again in N seconds.", "retry_after": N}}` |
| server error | an unhandled exception | HTTP 500, `{"detail": "Internal server error"}`; the cause is in the API log, never in the response |

Read the code with `response.json()["detail"]["code"]` for problem bodies.
Branch on the code, not on the message.

## Problem codes

| code | status | meaning |
|---|---|---|
| `asset.not_found` | 404 | no such asset, or not visible to you |
| `asset.name_taken` | 400 | another asset in the family has that name |
| `asset.already_archived` | 409 | archive called twice |
| `asset.not_archived` | 409 | restore called on an asset that is not archived |
| `list.invalid_sort` | 400 | `sort` is not `created_at`, `name` or `updated_at` |
| `list.invalid_order` | 400 | `order` is not `asc` or `desc` |
| `version.not_found` | 404 | no such version for that asset |
| `version.duplicate` | 400 | the version string already exists for the asset |
| `version.string_immutable` | 409 | a `PATCH` tried to change `version` |
| `version.immutable_after_publish` | 409 | a `PATCH` on a non-draft version changed something other than `changelog` or `metadata` |
| `version.content_fields_use_content_routes` | 409 | a `PATCH` tried to set content fields; use the content routes |
| `version.field_not_supported` | 409 | the field does not exist on this family's versions |
| `version.storage_placement_immutable_after_upload` | 409 | placement fields cannot change once an object key exists |
| `version.not_draft` | 409 | only draft versions can be deleted |
| `lifecycle.missing_status` | 422 | the lifecycle body has no `status` |
| `lifecycle.forbidden` | 409 | the transition is not one of the allowed edges |
| `module.approval_required` | 409 | a module version cannot be published before approval |
| `module.not_approved` | 403 | a module version must be approved before it can be downloaded |
| `content.conflict` | 409 | the version already has content; pass `replace=true` |
| `content.not_uploaded` | 404 | download requested for a version without uploaded bytes |
| `content.range_unsatisfiable` | 416 | the `Range` header is outside the object |
| `storage.invalid_key` | 400 | the storage backend cannot store this object key safely (filesystem backend: an empty, absolute, `.` or `..` segment, NUL, backslash, or over 1024 bytes), for example an upload named `..` |
| `storage.insufficient_space` | 507 | the storage volume is full or the write would leave less than `FILESYSTEM_MIN_FREE_BYTES` free (filesystem backend) |
| `storage.filesystem_not_configured` | 404 | a filesystem presigned URL was used on a Hub with no `FILESYSTEM_ROOT` |
| `storage.presigned_url_invalid` | 403 | a filesystem presigned URL's signature does not match the method, key and expiry of the request |
| `storage.presigned_url_expired` | 403 | a filesystem presigned URL is past its expiry |
| `storage.object_not_found` | 404 | a filesystem presigned download names an object that does not exist |
| `storage.invalid_content_length` | 400 | a filesystem presigned upload sent a negative `Content-Length` |
| `storage.incomplete_body` | 400 | a filesystem presigned upload's body was shorter or longer than its `Content-Length`; nothing was stored |
| `content.commit_failed` | 400 | a presigned upload could not be committed: no pending object key, the object is not in storage yet, or its size differs from `expected_size` |
| `content.missing_external_uri` | 422 | `uri` is required |
| `content.invalid_external_uri` | 400 | scheme not allowed for the family, or the URL guard refused the address |
| `content.invalid_size_bytes` | 422 | `size_bytes` is not an integer |
| `content.missing_endpoint_url` | 422 | `url` is required |
| `content.invalid_endpoint_url` | 400 | the endpoint URL was refused |
| `content.missing_inline_content` | 422 | `text` is required |
| `content.missing_artifact_id` | 422 | `artifact_id` is required |
| `content.artifact_not_found` | 404 | the referenced artefact does not exist or is not visible |
| `custody.invalid_mode` | 422 | `custody_mode` is not `custody`, `reference` or `tiered` |
| `custody.ingest_rejected` | 400 | custody policy refused the ingest, for example an unknown size when a quota applies |
| `custody.quota_exceeded` | 403 | the organisation's storage quota would be exceeded (quotas are Commercial) |
| `custody.retrieval_failed` | 502 | the Hub could not fetch the source URI |
| `custody.checksum_mismatch` | 422 | the fetched bytes do not match the declared or stored checksum |
| `governance.legal_hold` | 409 | purge refused because of a legal hold; this body is `{"detail": {"code": …, "message": …}}`, and it can only occur with the Commercial package installed, because Community has no legal holds |

## Other status codes you will see

| status | `detail` | cause |
|---|---|---|
| 400 | `project_id requires enterprise edition` | a Community write carried `project_id` |
| 400 | `Email already registered` | `POST /auth/register` with an existing email |
| 400 | `Invalid or expired reset link` | reset token unknown or past its lifetime |
| 400 | `Current password is incorrect` | change-password with a wrong current password |
| 400 | `Cannot approve version without uploaded package` | module approval before upload |
| 400 | `Version already exists` | module version publish with a duplicate version string |
| 401 | `Not authenticated` | missing, invalid, expired or revoked token or key |
| 401 | `Incorrect email or password` | login failed |
| 401 | `Valid metrics bearer token required` | `/metrics` without `METRICS_TOKEN` |
| 403 | `Insufficient permissions` | your role does not allow the operation |
| 403 | the edition message | a Commercial operation |
| 404 | `API key not found` | revoking a key that is not yours or does not exist |
| 413 | `File too large (max 200 MiB)` | module package over the limit |
| 503 | `database_unavailable` | `GET /api/health/ready` could not reach Postgres |
| 503 | `Authentication revocation check unavailable` | a bearer token was presented and Redis could not be consulted |
| 503 | `Token revocation is unavailable; the password was not changed` | change-password or reset-password could not record the revocation in Redis |
| 503 | `{"error": "key-load-failed", …}` | `/.well-known/hub-keys` could not load the signing key; verifiers should retry |

## The edition refusal

The 403 for a Commercial operation is deliberate, not a fault. A missing route
would give a client a 404, which cannot be told apart from a typo or an old
deployment; the stub keeps the operation visible in the schema and refuses it
in one predictable way. `EDITION=enterprise` alone does not lift it: the
separately distributed plugin must also be installed and validly licensed.
See [Community and Commercial](../explanation/community-and-commercial.md) and
[Editions](../EDITIONS.md).
