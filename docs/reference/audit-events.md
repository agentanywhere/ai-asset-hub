# Audit events

Every audit event is a row in the `audit_events` table with `id`,
`actor_user_id`, `action`, `resource_type`, `resource_id`, `details` (JSON) and
`created_at`. Admins read them with `GET /api/v1/audit/events`, filtered by
`action`, `resource_type`, `actor_user_id`, `since`, `until` and `limit`.

This list was collected from every `record_audit_event` call in
`backend/app/`. `{family}` is the singular family name: `model`, `dataset`,
`prompt`, `application`, `tool`, `artifact` or `module`.

## Catalogue

`resource_type` is the family name and `resource_id` is the asset id.

| action | written when | `details` |
|---|---|---|
| `{family}.create` | an asset is created | `name` |
| `{family}.update` | an asset is patched | `fields` |
| `{family}.archive` | an asset is archived | `reason` |
| `{family}.restore` | an asset is restored | |
| `{family}.purge` | an asset is purged | |
| `{family}.purge_refused` | a purge was refused for a legal hold (Commercial) | `code` |
| `{family}.version.create` | a version is created | `version_id`, `version` |
| `{family}.version.update` | a version is patched | `version_id`, `fields` |
| `{family}.version.delete` | a draft version is deleted | `version_id` |
| `{family}.version.lifecycle` | a lifecycle transition | `version_id`, `from`, `to` |
| `{family}.content.upload` | bytes uploaded through the API | `version_id` |
| `{family}.content.presign_upload` | a presigned upload URL was issued | `version_id`, `object_key` |
| `{family}.content.commit` | a presigned upload was committed | `version_id`, `object_key` |
| `{family}.content.external_uri` | a URI was attached, or ingested into custody | `version_id`, `uri_scheme`, `custody_effective`, `custody_reason` |
| `{family}.content.endpoint` | an endpoint was attached | `version_id` |
| `{family}.content.inline` | inline content was attached | `version_id` |
| `{family}.content.artifact_ref` | a reference to another artefact was attached | `version_id`, `artifact_id` |
| `{family}.content.detach` | content was detached | `version_id` |
| `content.verify` | a checksum verification ran | the verification result |
| `artifact.content.upload` | the legacy `POST /artifacts/{id}/upload` route | |

## Modules

Module actions go to the unified log with `resource_type` `module`, and also to
the separate module stream that `GET /api/v1/modules/audit/events` returns.

| action | written when |
|---|---|
| `publish_module_version` | a module version is submitted for approval |
| `upload_module_package` | a package is uploaded |
| `approve_module_version` | an admin approves |
| `reject_module_version` | an admin rejects |
| `module.supply_chain.update` | SBOM or signature fields change |
| `download_module_package` | a download URL is issued (module stream only) |

## Lineage, discovery and search

| action | `resource_type` |
|---|---|
| `lineage.edge.create`, `lineage.edge.delete` | `lineage_edge` |
| `discovery.featured.create`, `discovery.featured.delete` | the pinned asset's family |
| `saved_search.create`, `saved_search.delete` | `saved_search` |
| `embedding.backfill` | `embedding` |

## Accounts

| action | `resource_type` | notes |
|---|---|---|
| `login`, `logout` | `user` | login `details` carry `method` and `ip`; logout records whether the token was revoked |
| `password_change`, `password_reset_request`, `password_reset_complete` | `user` | change and complete carry `tokens_revoked: true` |
| `user_register` | `user` | `email`, `role` |
| `api_key_create`, `api_key_revoke` | `api_key` | |
| `rate_limit_lockout` | `auth` | `account`, `ip` |

## How the log behaves

- **Same transaction.** Catalogue, lineage and account events are written in
  the same database transaction as the change. If the write fails, the request
  fails and the change is rolled back.
- **Best-effort exceptions.** The login, lockout and `content.verify` events
  are wrapped so that an audit failure logs a warning instead of failing the
  sign-in or the verification.
- **Append-only in Community.** There is no route that edits or deletes
  events. Pruning (`POST /api/v1/audit/prune`) and the CEF and PDF exports are
  Commercial.
- **No forwarding in Community.** `backend/app/core/siem_audit.py` passes each
  event to the Commercial package when it is installed and does nothing
  otherwise; the `AUDIT_SYSLOG_*` settings are not read by Community code.
- **Retention.** Community keeps events until you delete them from the
  database yourself.
