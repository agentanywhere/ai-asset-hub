# Data model

The Postgres tables behind the Hub, from the SQLAlchemy models in
`backend/app/models/`. The schema itself is created and changed only by the
Alembic migrations in `backend/alembic/versions/` (revisions numbered `001` to `036`);
the models describe it. This page is a map, not a contract: the
[extension guide](../EXTENDING.md#third-party-implementations-what-we-will-and-will-not-promise)
says the schema can change between releases.

## Contents

- [Overview](#overview)
- [Assets and versions](#assets-and-versions)
- [The content block](#the-content-block)
- [Lineage, audit and discovery](#lineage-audit-and-discovery)
- [Users and credentials](#users-and-credentials)
- [Tables used only by the Commercial package](#tables-used-only-by-the-commercial-package)

## Overview

```mermaid
erDiagram
    model_assets ||--o{ model_versions : "has"
    dataset_assets ||--o{ dataset_versions : "has"
    prompt_assets ||--o{ prompt_versions : "has"
    application_assets ||--o{ application_versions : "has"
    tool_assets ||--o{ tool_versions : "has"
    artifact_assets ||--o{ artifact_versions : "has"
    module_assets ||--o{ module_versions : "has"
    artifact_assets ||--o{ model_versions : "referenced by artifact_id"
    users ||--o{ api_keys : "owns"
    users ||--o{ saved_searches : "owns"
    users ||--o{ password_reset_tokens : "has"
    asset_lineage_edges }o--o{ model_assets : "from or to, by type and id"
    audit_events }o--o{ users : "actor_user_id"
```

Lineage edges, audit events, embeddings, featured pins and usage events refer
to assets by an `asset_type` string and an id, not by foreign key, so one
table can point at any family. Every content-bearing version table (not only
`model_versions`) can reference an artefact through `artifact_id`.

## Assets and versions

Each family has an asset table (the stable identity) and a version table (facts
at a point in time).

| family | asset table | version table | version-only columns |
|---|---|---|---|
| models | `model_assets` | `model_versions` | `framework`, `task` |
| datasets | `dataset_assets` | `dataset_versions` | `type`, `format`, `legacy_storage_path` |
| prompts | `prompt_assets` | `prompt_versions` | `template`, `variables` |
| applications | `application_assets` | `application_versions` | `deployment_environment` |
| tools | `tool_assets` | `tool_versions` | `deployment_environment` |
| artifacts | `artifact_assets` | `artifact_versions` | |
| modules | `module_assets` | `module_versions` | `compatibility`, `dependencies`, `publish_status`, `requested_by_user_id`, `approved_by_user_id`, `approved_at`, `rejection_reason`, `sbom_json`, `signature_b64`, `signing_key_id` |

**Common asset columns.** `id` (UUID string), `name`, `description`, `owner`,
`tags` (JSON), `organization_id`, `project_id`, `created_at`, `updated_at`,
and from the archive mixin `archived_at`, `archived_by_user_id`,
`archive_reason`. All families except modules also carry `data_sensitivity`,
`export_controlled`, `approval_status`, `approval_notes`, `approved_at`,
`approved_by_user_id`, `eu_ai_act_risk_category` and `governance_attestation`.

**Family-specific asset columns.**

| table | extra columns |
|---|---|
| `model_assets` | `license`, `model_card`, `jurisdiction`, `data_residency_region`, `sovereignty_class`, `is_public` |
| `application_assets`, `tool_assets` | `task`, `framework`, `license`, `status`, `metadata`; tools also `type` |
| `artifact_assets` | `type`, `storage_path`, `file_size`, `content_type`, `metadata` (the storage columns mirror the latest uploaded version) |
| `module_assets` | `org_scope`, `project_scope`, `visibility`, `created_by_user_id` |

**Common version columns.** `id`, the parent foreign key (`model_id`,
`dataset_id`, …), `version` (your string; the API refuses a duplicate for the same asset), `changelog`,
`metadata` (JSON; the column is `metadata_` in Python), the content block below,
and the lifecycle columns `lifecycle_status` (`draft`, `published`,
`deprecated`, `retired`), `lifecycle_changed_at` and `lifecycle_changed_by`.

In Community, `organization_id` and `project_id` stay empty: organisations and
projects are Commercial, and a write that sets `project_id` is refused.

## The content block

`backend/app/models/version_base.py` defines the columns every version uses to
say what content it has. `content_kind` says which of the others are in use.

| column | meaning |
|---|---|
| `content_kind` | `none`, `uploaded`, `external_uri`, `artifact_ref`, `inline` or `endpoint` |
| `storage_path` | object key in the Hub's storage, for `uploaded` |
| `external_uri` | the pointer, for `external_uri` |
| `artifact_id` | the referenced artefact, for `artifact_ref` |
| `inline_content` | the text, for `inline` |
| `endpoint_url` | the endpoint, for `endpoint` |
| `checksum_sha256` | SHA-256 of the stored bytes, or one you declared for a pointer |
| `checksum_verified_at` | when `POST …/content/verify` last matched |
| `file_size`, `content_type`, `media_type` | object metadata |
| `storage_backend`, `storage_bucket`, `storage_region` | placement; empty means the deployment default |
| `custody_mode` | an explicit per-version custody override |

The custody state of a URI ingest (`retrieval_status`, `source_uri`, the
signature and its key id) is kept in `metadata.custody` on the version.
Migrations add database CHECK constraints over these columns, which is why the
test suites insist on Alembic rather than `create_all`.

## Lineage, audit and discovery

| table | columns | notes |
|---|---|---|
| `asset_lineage_edges` | `id`, `from_asset_type`, `from_asset_id`, `to_asset_type`, `to_asset_id`, `relation`, `created_at` | one directed edge |
| `audit_events` | `id`, `actor_user_id`, `action`, `resource_type`, `resource_id`, `details`, `created_at` | append-only in Community; see [Audit events](audit-events.md) |
| `module_audit_events` | `id`, `module_id`, `module_version_id`, `actor_user_id`, `action`, `details`, timestamps | the module event stream |
| `asset_embeddings` | `id`, `asset_type`, `asset_id`, `embedding` | for semantic search |
| `featured_pins` | `id`, `asset_type`, `asset_id`, `sort_order`, `created_at` | admin-pinned discovery entries |
| `usage_events` | `id`, `event_type`, `asset_type`, `asset_id`, `user_id`, `organization_id`, `created_at` | usage analytics |
| `saved_searches` | `id`, `user_id`, `name`, `params` | per-user filters |

## Users and credentials

| table | columns | notes |
|---|---|---|
| `users` | `id`, `email` (unique), `hashed_password` (bcrypt), `role` (`viewer`, `editor`, `admin`), `full_name`, `is_active`, `organization_id`, `oidc_sub`, `saml_name_id`, `scim_external_id`, `scim_extension_role` | the identity-provider columns are used only by the Commercial package |
| `api_keys` | `id`, `user_id`, `key_hash` (SHA-256 of the key), `name`, `key_prefix` (display only), `revoked_at` | the plaintext key is never stored |
| `password_reset_tokens` | `id`, `user_id`, `token_hash`, `expires_at`, `created_at` | one-time, hashed |

Revoked access tokens are not in Postgres. Redis keeps revoked token ids
(logout) and a per-user cutoff time (password change or reset) until the
affected tokens would have expired.

## Tables used only by the Commercial package

These tables exist in the Community schema so that one database can serve
either edition. No Community route writes them.

`organizations`, `organization_idp`, `projects`, `user_project_memberships`,
`organization_policies`, `organization_monthly_usage`,
`cross_tenant_asset_grants`, `legal_holds`, `resource_retention_policies`,
`integration_sources`, `external_catalog_entries`, `scim_groups`,
`scim_group_members`, `scim_group_mappings`, `benchmark_presets`,
`evaluation_runs`, `experiment_runs`.
