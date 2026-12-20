# User guide

What AI Asset Hub models, why it is shaped the way it is, and how to drive it.
If you have not started the stack yet, do [QUICKSTART.md](QUICKSTART.md) first.
For endpoint-by-endpoint detail see [API-REFERENCE.md](API-REFERENCE.md); this
guide is about the concepts behind the endpoints.

## Contents

- [The idea](#the-idea)
- [The seven families](#the-seven-families)
- [Versions and lifecycle](#versions-and-lifecycle)
- [Content custody](#content-custody)
- [Lineage](#lineage)
- [Audit](#audit)
- [API keys and authentication](#api-keys-and-authentication)
- [Search and discovery](#search-and-discovery)
- [The demo catalogue](#the-demo-catalogue)
- [The edition boundary](#the-edition-boundary)
- [Where to go next](#where-to-go-next)

## The idea

Most teams already know which models and datasets they have. What they cannot
do, when someone asks, is prove it: prove which bytes a version pointed at,
prove that they have not changed, prove who approved the thing and when, and
prove what it was derived from. The catalogue is the easy half. The evidence is
the half that is usually missing.

So the Hub is built around three ideas that repeat everywhere:

**An asset is an identity; a version is a fact about it at a point in time.**
Names, owners and tags live on the asset. Frameworks, files, checksums,
endpoints and lifecycle state live on versions. You never mutate history to
record a change; you add a version.

**Content is a decision, not an assumption.** A version can hold bytes, or
point at bytes somewhere else. The Hub is explicit about which, because
"we have the model" and "we have a URL that claimed to be the model last March"
are very different statements to make to an auditor.

**Consequential actions produce audit records.** Creation, patching, content
attachment, verification, lifecycle transitions, archival and purge all write
audit events, in the same database transaction as the change they describe.

## The seven families

Seven asset families share one router factory (`backend/app/api/_asset_router.py`), so
list, get, create, patch, archive, restore, purge, versioning and lifecycle
behave identically across all of them. Where a family differs, it differs for a
reason stated below.

| family | path | what it is for |
|---|---|---|
| Models | `/api/v1/models` | trained models and their weights |
| Datasets | `/api/v1/datasets` | training, evaluation and reference data |
| Prompts | `/api/v1/prompts` | prompt templates and their variables |
| Applications | `/api/v1/applications` | deployed applications built on the above |
| Tools | `/api/v1/tools` | callable tools and functions agents can use |
| Artifacts | `/api/v1/artifacts` | any other file that needs an identity and a checksum |
| Modules | `/api/v1/modules` | packaged, distributable units with an approval gate |

Each family exposes the same core shape:

```text
GET    /api/v1/{family}                       list, filter, paginate
POST   /api/v1/{family}                       create
GET    /api/v1/{family}/{id}                  read
PATCH  /api/v1/{family}/{id}                  update
DELETE /api/v1/{family}/{id}                  archive (soft)
POST   /api/v1/{family}/{id}/restore          un-archive
DELETE /api/v1/{family}/{id}/purge            permanent removal
GET    /api/v1/{family}/{id}/versions         list versions
POST   /api/v1/{family}/{id}/versions         create a version
GET    /api/v1/{family}/{id}/versions/{vid}   read a version
PATCH  /api/v1/{family}/{id}/versions/{vid}   update a version
DELETE /api/v1/{family}/{id}/versions/{vid}   delete a version
POST   /api/v1/{family}/{id}/versions/{vid}/lifecycle
```

Only `name` is required to create an asset in any family. Names are unique
within an organisation, and a clash returns HTTP 400 with the code
`asset.name_taken` rather than a generic validation error.

Family-specific behaviour worth knowing:

- **Models** carry sovereignty metadata: `jurisdiction`,
  `data_residency_region` and `sovereignty_class`, plus a `model_card`. Only a
  platform administrator (an admin with no organisation) can set `is_public`;
  the field is silently dropped from anyone else's patch rather than rejected,
  so a normal editor cannot promote their own asset to the public catalogue by
  accident or otherwise.
- **Datasets** still accept a `storage_path` on version creation. It is
  deprecated. A value that looks like a URI becomes an `external_uri`; a plain
  path is retained for response compatibility but is **not** treated as content
  the Hub owns. Use the content routes instead.
- **Prompts** have no content routes at all. Prompt text is inline content set
  from the `template` field when the version is created, because a prompt
  template is small, is the thing itself rather than a pointer to it, and
  benefits from being diffable in the database. Prompts add
  `POST /api/v1/prompts/{id}/preview` for rendering a template with variables.
  Choose a version with `version`, or leave it out for the newest. A variable you
  do not supply stays in the text as `{{name}}`; it is not an error.
- **Applications** get a `1.0` version created automatically on asset creation,
  and versions carry a `deployment_environment`.
- **Artifacts** keep denormalised `storage_path`, `file_size` and
  `content_type` on the asset itself, synchronised with the most recent
  uploaded version, and retain two legacy direct routes
  (`POST /api/v1/artifacts/{id}/upload`, `GET /api/v1/artifacts/{id}/download-url`)
  for callers written before versioning existed.
- **Modules** are the only family with a publication gate. A new version starts
  at `publish_status: "pending_approval"`; an administrator calls
  `POST /api/v1/modules/{id}/versions/{vid}/approve` or `/reject`. Only approved
  versions are downloadable, and any change to the package resets approval back
  to pending. Modules also carry an SBOM (`sbom_json`), a detached signature
  (`signature_b64`, `signing_key_id`) and a
  `PATCH .../supply-chain` route for updating them, plus
  `POST .../verify-signature`.

## Versions and lifecycle

Version strings are yours; the Hub does not impose semantic versioning. What it
does impose is a state machine, in `backend/app/core/content_block.py`:

![The four lifecycle states and the moves allowed between them](img/lifecycle.svg)

```text
draft ──▶ published ──▶ deprecated ──▶ retired
                            │
                            └──▶ published   (un-deprecate)
```

Four states, and only those edges. `retired` is terminal. A same-state
transition is refused rather than treated as a no-op, so `draft → draft` is an
error and not a silent success. An illegal edge returns HTTP 409 with the code
`lifecycle.forbidden` and a message naming both ends of the edge.

```sh
curl -s -X POST \
  "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/lifecycle" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"status": "published"}'
```

Each transition stamps `lifecycle_changed_at` and `lifecycle_changed_by` and
writes a `{family}.version.lifecycle` audit event recording the `from` and `to`
states.

Modules add one rule on top: a version cannot reach `published` unless its
`publish_status` is already `approved`, which returns HTTP 409
`module.approval_required`. In practice you do not publish a module separately:
approving it sets the lifecycle to `published` in the same step. See
[Publish a module through approval](tutorials/module-approval.md).

The `ahub` CLI offers the same three targets: `version-lifecycle --status`
accepts `published`, `deprecated` and `retired`.

### Archive, restore, purge

`DELETE` on an asset archives it. Archived assets vanish from lists and search
by default, can be listed with `?archived=true`, and can be brought back with
`POST .../restore`. `DELETE .../purge` is the permanent one and it is
deliberately a separate verb, separately authorised, and separately audited.
Administrators can see everything currently archived through
`GET /api/v1/admin/archived`.

## Content custody

This is the part worth reading slowly, because it is where the Hub differs most
from an ordinary registry.

A version's `content_kind` is one of six values:

| kind | meaning | Hub holds bytes |
|---|---|---|
| `none` | no content attached yet | no |
| `uploaded` | the Hub stored the object itself | **yes** |
| `external_uri` | a pointer to `s3://`, `hf://`, `oci://`, `https://` and similar | no |
| `artifact_ref` | a pointer to another artefact already in this Hub | no |
| `inline` | small content stored directly in the database, as prompts use | yes, trivially |
| `endpoint` | a served endpoint rather than a file | no |

The routes, on every family except prompts:

```text
POST   .../content/upload            multipart, Hub streams and hashes it
POST   .../content/presign-upload    get a presigned URL for a direct client upload
POST   .../content/commit            finalise a presigned upload
POST   .../content/external-uri      record a pointer
POST   .../content/artifact-ref      point at another artefact
POST   .../content/endpoint          record a served endpoint
POST   .../content/inline            store small content inline
POST   .../content/verify            recompute and compare the checksum
GET    .../content/download          stream the bytes back
GET    .../content/download-url      presigned download URL
DELETE .../content                   detach
```

### Custody modes

Whether the Hub *takes custody* of content offered as a URI is a policy
decision, resolved in `backend/app/core/custody.py`. Three modes:

- **`custody`**: the Hub retrieves the bytes and stores them under the
  organisation's placed backend. It then owns a copy, and can hash it whenever
  it likes.
- **`reference`**: the Hub records the URI or endpoint and stores nothing.
- **`tiered`**: the product default, expanded by **asset type**:

  | expands to custody | expands to reference |
  |---|---|
  | `model`, `dataset`, `module`, `artifact` | `prompt`, `application`, `tool` |

The reasoning behind tiered is worth stating, because the obvious alternative
looks better and is not. A size threshold would be non-deterministic at ingest:
many upstream URIs (`s3://`, `hf://`, `oci://`) do not expose a reliable
`Content-Length` before you transfer the object, so the same request could
resolve differently on two attempts. Asset type is stable, obvious to an
operator, and matches what a residency statement is actually about. The
weight-bearing, residency-sensitive types hold bytes; templates, endpoints and
thin metadata stay as pointers.

Set the deployment default with `DEFAULT_CUSTODY_MODE`. Override per ingest, in
this precedence order: the `custody_mode` field on the request body, then the
`version.custody_mode` column, then legacy `metadata.custody_mode`, then a
model's `governance_attestation.custody_mode`, then the organisation's
`default_custody_mode`, then the deployment setting.

### What custody refuses to do

Two refusals are deliberate and will look like bugs if you have not been told
about them.

If an organisation has `max_artifact_storage_bytes` set and the Hub cannot
learn the object's size before transferring it, custody ingest is **refused**
rather than attempted:

```text
Custody ingest requires a known object size (Content-Length or declared size)
when max_artifact_storage_bytes is set, so quota can be enforced before any
bytes move
```

Supply `size_bytes` on the request if the source will not give a
`Content-Length`. The alternative, starting an unbounded pull and discovering
the quota breach halfway through, is worse.

If custody is intended but the URI scheme is not `http` or `https`, the
retrieval worker cannot fetch it. The Hub keeps the URI as a pointer, records
`retrieval_status: "unsupported_scheme"` with an explanatory error, and does
not silently invent a second storage semantics.

Object keys are deterministic: `custody/{type}/{version_id}/blob`. A retried
ingest overwrites the same key rather than leaving a second orphaned blob.

### Checksums, signatures and receipts

Every uploaded object gets a SHA-256 computed over what the Hub actually
stored. `POST .../content/verify` re-reads the object and recomputes it, then
stamps `checksum_verified_at` and writes a `content.verify` audit event. That
protects against silent corruption in storage.

A **custody receipt** goes further: it is the Hub's Ed25519 signature over the
ASCII string `sha256:<hex>`, which anybody can check against the public key at
`/.well-known/hub-keys` without trusting the Hub's own API. Three fields are
all a verifier needs:

```json
{
  "checksum_sha256": "…",
  "signature_b64": "…",
  "signing_key_id": "hub-…"
}
```

Signing is automatic on the URI-ingest custody path, where
`backend/app/workers/retrieval.py` signs the digest after pulling and hashing. A direct
multipart upload records the checksum but does not sign it by itself; module
publishers can also attach an externally produced signature through the
supply-chain patch route. See [QUICKSTART.md](QUICKSTART.md) for a worked
verification and [MEASURED-REPORT.md](MEASURED-REPORT.md) for the release
evidence.

The key itself comes from `HUB_SIGNING_KEY_B64URL` and `HUB_SIGNING_KID`. If
neither is set the API generates one on first boot and publishes it under a
`hub-dev-` identifier, which `scripts/assert_hub_keys.py` refuses. Configure a
real key before anyone outside your team relies on your receipts, and back up
the private half: lose it and every receipt you have ever issued becomes
unverifiable.

### Presigned uploads

For anything large, ask for a presigned URL, PUT straight to object storage,
then tell the Hub to finalise:

```text
POST .../content/presign-upload   ->  { "upload_url": "…", "object_key": "…", "expires_seconds": 900 }
PUT  <that url>                        (direct to storage, bypasses the API)
POST .../content/commit                Hub stats the object and records it
```

TTLs are set by `CONTENT_PRESIGN_UPLOAD_TTL_SECONDS` and
`CONTENT_PRESIGN_DOWNLOAD_TTL_SECONDS`. Keep them short. A presigned URL is a
bearer credential for one object.

## Lineage

Lineage records how assets relate: this model was trained on that dataset, this
application uses that model.

![A dataset, a model, its evaluation report, and an application that uses the model, a prompt and a tool](img/lineage.svg)

```sh
# assert an edge
curl -s -X POST "$HUB/api/v1/lineage/edges" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{
        "from_asset_type": "dataset", "from_asset_id": "'"$DATASET_ID"'",
        "to_asset_type":   "model",   "to_asset_id":   "'"$MODEL_ID"'",
        "relation": "trained_on"
      }'

# walk one hop out from an asset
curl -s "$HUB/api/v1/lineage/neighbors?asset_type=model&asset_id=$MODEL_ID" \
  -H "Authorization: Bearer $TOKEN"

# remove an edge
curl -s -X DELETE "$HUB/api/v1/lineage/edges/$EDGE_ID" \
  -H "Authorization: Bearer $TOKEN"
```

All five fields are required on an edge. Neighbour queries respect the active
catalogue visibility rules. Community is single-tenant and does not provide
organisation or project isolation; a composed Commercial deployment supplies
those predicates.

Community gives you edges and one-hop neighbours. The whole-graph query,
`GET /api/v1/lineage/graph`, is a Commercial route and answers HTTP 403 here.
Walk it yourself with repeated neighbour calls if you need more than a hop.

## Audit

```sh
curl -s "$HUB/api/v1/audit/events?resource_type=model&limit=50" \
  -H "Authorization: Bearer $TOKEN"
```

Filter by `action`, `resource_type`, `actor_user_id`, `since`, `until` and
`limit`. Every event carries the actor, the resource, a timestamp and a
free-form `details` object.

Reading the audit log is admin-only. Two design points. Catalogue, lineage and
account events are written in the same transaction as the change, so if the
event cannot be recorded the change is rolled back and the request fails; only
the login, lockout and `content.verify` events are best-effort, so that an
audit failure cannot lock people out or fail a read-only check. And audit is append-only in Community. The pruning route
(`POST /api/v1/audit/prune`) and the CEF and PDF export routes are Commercial
and return 403. Modules keep their own event stream at
`GET /api/v1/modules/audit/events`.

## API keys and authentication

Two credentials, one for humans and one for machines.

**Bearer tokens** come from `POST /api/v1/auth/login`, which takes
form-encoded `username` and `password`, not JSON. They expire on
`ACCESS_TOKEN_EXPIRE_MINUTES` and are what the web interface uses.

**API keys** are for scripts, CI and SDKs:

```sh
curl -s -X POST "$HUB/api/v1/auth/api-keys" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name": "ci-publisher"}'
```

Send them as `X-API-Key`. In Community only an admin can mint, list or revoke
keys, and a key acts with the rights of the admin who minted it. The plaintext
value is returned once at creation and never again; only a hash is stored. List them with `GET /api/v1/auth/api-keys`
and revoke with `DELETE /api/v1/auth/api-keys/{key_id}`. Revocation is
immediate, not eventual.

Roles are `viewer`, `editor` and `admin`. Viewers read. Editors create, patch,
attach content, move lifecycles, write lineage, and archive and restore. Admins
additionally purge, approve modules, read the audit log, and manage users and
API keys. The full matrix is in
[Roles and permissions](reference/roles-and-permissions.md). Rate limiting is applied per authenticated principal, defaulting
to 600 requests per minute (`RATE_LIMIT_AUTHENTICATED_PER_PRINCIPAL`), with
tighter separate limits on login, password reset and SCIM.

## Search and discovery

Search is one endpoint across all families:

```sh
curl -s "$HUB/api/v1/search?q=classifier&asset_type=model&tag=production" \
  -H "Authorization: Bearer $TOKEN"
```

Filters: `asset_type`, `owner`, `tag`, `task`, `framework`, `license`,
`status`, `data_sensitivity`, `export_controlled`, `content_kind`, `limit`, and
`semantic`. Semantic search needs `OPENAI_API_KEY` to be configured; without it
the parameter is inert and you get keyword matching. `POST /api/v1/embed/backfill`
generates embeddings for assets registered before you enabled it.

Per-family list endpoints take `skip`, `limit`, `q`, `tag`, `owner`, `status`,
`archived`, `data_sensitivity`, `export_controlled`, `project_id`, `sort`,
`order` and `envelope`. Sorting is restricted to `created_at`, `name` and
`updated_at`; anything else returns a 400 that names the allowed set. Every
list endpoint is paginated. There are no unbounded list routes, deliberately.

Saved searches persist a filter set: `GET`, `POST` and `DELETE` under
`/api/v1/saved-searches`.

Discovery is the browse surface rather than the query surface:

```text
GET  /api/v1/discovery/recent
GET  /api/v1/discovery/trending
GET  /api/v1/discovery/for-you
GET  /api/v1/discovery/recommendations?asset_type=model&asset_id=…
GET  /api/v1/discovery/featured
POST /api/v1/discovery/featured
POST /api/v1/discovery/assist
```

All of it is scoped to the active catalogue visibility rules. `?scope=` values
that ask for cross-organisation recommendations are Commercial and refused
with 403. Community discovery is intended for one tenant and must not be used
as evidence of organisation isolation.

Usage analytics sit alongside at `/api/v1/analytics/events`,
`/api/v1/analytics/top-assets` and `/api/v1/analytics/org-dashboard`, with
aggregate counts on `/api/v1/dashboard/stats`.

## The demo catalogue

Community development compose and `.env.example` turn `SEED_DEMO` on. A fresh
`make demo` or `docker compose up` after `cp .env.example .env` therefore
plants evaluation rows on first boot. The Settings class still defaults
`seed_demo` to false; production compose defaults the variable off. Seeding
does not differ by edition. The same catalogue and the same
`POST /api/v1/demo/seed` exist on both sides of the line. Community's 403 on
Commercial routes is the edition stub, not a seeded fixture.

This catalogue is for evaluation. It is not a fixture the unit suite depends
on. The tests that *do* look for it are the ones that turn seeding on
themselves:

- `backend/tests/integration/test_seed_gating.py` creates and counts
  `finance-risk-model` to prove the flag and idempotence by name.
- `backend/tests/unit/test_seed_production_guard.py` calls `seed_demo_assets`
  against production-shaped settings and must not open a database.
- `scripts/functional_ephemeral_runners.py` boots throwaway stacks with
  `SEED_DEMO` true or false and asserts `finance-risk-model` present or absent.
- `scripts/generate_functional_test_cases_xlsx.py` describes those cases in
  the functional catalogue.

None of those require you to have left the development compose seed in place.

### Users the stack also creates

These are not `SEED_DEMO`. They run on every development boot from
`ensure_admin_user` and `ensure_demo_user`.

| email | role | why |
|---|---|---|
| `admin@localhost` | admin | Bootstrap operator. Password `admin-change-me` unless you overrode it. |
| `demo@localhost` | viewer | Published demo login when `DEMO_MODE=true`. Password `demo-change-me`. Read-only enough to browse the catalogue without writing. |

### Assets the seed creates

Each name is unique. A second boot does not duplicate a name that already
exists. It also does not skip the rest of the list because you already created
genuine assets under other names.

| family | name | what it is for |
|---|---|---|
| Models | `finance-risk-model` | Credit-risk classifier (`finance`, `fraud`, `classification`). Two versions, `1.0` and `1.1`, so version history has something to list. |
| Models | `demo-llm-13b` | Text generation (`nlp`, `generation`). |
| Models | `demo-embedding-small` | Embeddings for RAG (`rag`, `embeddings`). |
| Datasets | `customer_support_dataset` | RAG support corpus, version `1.2`, JSON. |
| Datasets | `lead_training_data` | Lead-scoring training data, CSV. |
| Datasets | `product_faq_dataset` | FAQ corpus for chatbots. |
| Prompts | `sales_email_prompt` | Outbound sales template with `industry` and `role` variables, stored inline. |
| Prompts | `support_summary_prompt` | Support-ticket summary template, inline. |
| Prompts | `risk_assessment_prompt` | Risk classification template, inline. |
| Applications | `fraud-detection-service` | A production-status inference service owned by the risk team. |
| Tools | `salesforce_connector` | CRM connector (`api`), production. |
| Tools | `email_api` | Email deliverability API, experimental. |
| Artifacts | `finance-model-weights-v1` | Named as weights for `finance-risk-model` v1.0. The seed stores a `storage_path` string; it does not upload bytes. |
| Modules | *(none)* | The seed creates no module. |

Why this mix: seven families except modules, tags that search can hit
(`finance`, `rag`, `support`), one model with two versions, and inline prompt
text you can open without fetching object storage.

What it does **not** demonstrate, even though the product can:

- **Custody.** Seeded model versions have `content_kind=none`, no SHA-256, no
  verified-at timestamp, no receipt. Walk [QUICKSTART.md](QUICKSTART.md) for
  that.
- **Lineage.** No edge is created between the weights artefact and the model
  version that the description alludes to.
- **A Commercial 403.** That is Community edition behaviour on
  `GET /api/v1/enterprise/organizations`, independent of the seed.

### How to return to an empty Hub

`SEED_DEMO=false` only stops the next boot from planting missing demo names. It
does not delete anything. Postgres lives in the `pgdata` volume and the object
store in `seaweedfsdata`. From the repository root:

```sh
docker compose down -v
```

Then start again. Omit `-v` if you only wanted the containers stopped. Do not
run `-v` on a deployment that holds real data.

An admin can also call `POST /api/v1/demo/seed` at any time. That path plants
the same names even when `SEED_DEMO` is false.

## The edition boundary

Community publishes 298 documented operations. 209 of them work. The other 89
are Commercial route seams that answer HTTP 403 with:

```json
{"detail": "This feature requires the Commercial Edition. See docs/EDITIONS.md."}
```

Those stubs exist on purpose. A missing route gives a client a 404, which is
ambiguous: is the feature absent, is the path wrong, is the deployment old? A
403 with an edition message is unambiguous, and it means a client written
against the full API surface fails in one predictable way rather than several
unpredictable ones.

What is behind the boundary, in this release: organisation and project
administration, cross-tenant governance and grants, legal holds and retention
policies, catalogue approval workflow, SCIM provisioning, OIDC and SAML single
sign-on, LDAP directory sync, integration sources and outbound mirroring to
MLflow, Hugging Face and Harbor, evaluation and experiment tracking, the
compliance pack and PDF and CEF exports, whole-graph lineage, observability
runtime and alert hints, and audit pruning.

What is explicitly **not** behind it: security primitives, custody and
signature verification, the whole seven-family object model, and the SDK.
Organisation and project isolation are Commercial capabilities in this
release; Community is single-tenant. The boundary must never move a security
primitive such as signature verification behind a paid gate.

The full manifest is `COMMERCIAL_ROUTE_MANIFEST` in
`backend/app/core/commercial_routes.py`. Ask any running Hub which side of the
line it is on:

```sh
curl -s "$HUB/api/v1/edition"
```

Storage is the one place where the line is subtle. Choosing a backend is
Community: point the whole deployment at the bundled SeaweedFS, at S3, at any S3-compatible
endpoint, or at Azure Blob. Orchestrating *several* backends in one deployment,
with per-asset placement or per-tenant storage isolation, is Commercial. See
[EXTENDING.md](EXTENDING.md).

## Where to go next

- [DOCKER.md](DOCKER.md) for running the stack properly
- [EXTENDING.md](EXTENDING.md) for storage backends and plugin seams
- [CONSUMER-CI.md](CONSUMER-CI.md) for gating a pipeline on a Hub
- [FAQ.md](FAQ.md) and [TROUBLESHOOTING.md](TROUBLESHOOTING.md)
