# Glossary

Terms as these documents and the code use them.

| term | meaning |
|---|---|
| AI Asset Hub | this product. Some AgentAnywhere materials call it Model Hub. "The Hub" for short. |
| `admin` | the role that can also purge, approve modules, read the audit log, and manage users and API keys. See [Roles and permissions](reference/roles-and-permissions.md). |
| API key | a long-lived credential for scripts, starting `ahub_`, sent as `X-API-Key`. Only its SHA-256 hash is stored. In Community, only admins mint them. |
| archive | a reversible soft delete (`DELETE /{family}/{id}`). Archived assets leave lists and search until restored. |
| artefact | the British spelling used in prose for a file-like asset; the family and its routes are spelled `artifacts`. |
| asset | a stable identity in the catalogue: a name, an owner, tags and descriptive metadata. Changes over time live on its versions. |
| audit event | a row recording who did what to which resource, and when. See [Audit events](reference/audit-events.md). |
| bearer token | the short-lived JWT that login returns, sent as `Authorization: Bearer …` or in the `auth_token` cookie. |
| checksum | the SHA-256 of the bytes the Hub stored, in `checksum_sha256`. |
| Commercial edition | the separately distributed package that adds organisational-scale features. Selected with `EDITION=enterprise`, which also requires the installed, licensed package. |
| Commercial operation | one of the 89 operations in `COMMERCIAL_ROUTE_MANIFEST`. In Community it answers HTTP 403 with the edition message. |
| Community edition | this Apache-2.0 repository; single-tenant. |
| content | what a version points at or holds: uploaded bytes, an external URI, an endpoint, inline text, or a reference to another artefact. |
| `content_kind` | which kind of content a version has: `none`, `uploaded`, `external_uri`, `artifact_ref`, `inline` or `endpoint`. |
| custody | the Hub holding its own copy of the bytes, as opposed to a pointer. |
| custody mode | `custody`, `reference` or `tiered`: whether the Hub fetches a URI's bytes. `tiered`, the default, decides by family. |
| custody receipt | three fields, `checksum_sha256`, `signature_b64` and `signing_key_id`, that let anyone confirm the Hub signed that digest. See [Custody and receipts](explanation/custody-and-receipts.md). |
| demo catalogue | the evaluation rows planted when `SEED_DEMO=true`. See [User guide](USER-GUIDE.md#the-demo-catalogue). |
| `DEMO_MODE` | a setting that creates a read-only demo user and, on loopback deployments only, publishes its password on `GET /api/v1/edition`. |
| `editor` | the role that can create and change catalogue content but not purge or administer. |
| edition message | `{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}` |
| family | one of the seven asset types: models, datasets, prompts, applications, tools, artifacts, modules. |
| `hub-dev-` key | a signing key the Hub generated for itself because none was configured. Published with `"dev": true`, refused by `scripts/assert_hub_keys.py`. |
| key document | the JSON at `/.well-known/hub-keys` that publishes the Hub's public signing key (`spec: hub-keys/1`). |
| `kid` | key identifier. A configured key is published as `hub-<HUB_SIGNING_KID>`. |
| lifecycle | a version's state: `draft`, `published`, `deprecated` or `retired`, with fixed allowed transitions. |
| lineage edge | a directed link between two assets with a free-text `relation`, such as `trained_on`. |
| module | the family for packaged, distributable units, with an approval gate (`pending_approval`, `approved`, `rejected`). |
| page envelope | the list response shape `{"items", "total", "skip", "limit"}`. |
| platform administrator | an admin whose `organization_id` is empty, which in Community is normally every admin. Only they can set a model's `is_public`. |
| presigned URL | a time-limited URL that lets a client read or write one object in storage directly. |
| problem body | the error shape `{"detail": {"detail", "code", "field"}}`. See [Errors](reference/errors.md). |
| purge | permanent deletion of an asset, its versions and their stored objects. Admin only. |
| retrieval worker | the code that fetches an `http` or `https` URI into custody, inside the request. |
| SBOM | software bill of materials; stored on module versions as `sbom_json`. |
| startup guard | `validate_runtime_configuration`, which refuses to start with shipped secrets or unsafe settings. |
| test stack | the isolated Compose project `aihub-test` driven by `scripts/test_stack.sh`, on ports 19000 and up. |
| `TRUSTED_PROXIES` | the setting that lists the reverse proxies whose `X-Forwarded-For` the API believes; empty by default, which means the header is ignored. |
| URL guard | the check that refuses outbound requests to private, loopback, link-local and reserved addresses. |
| version | a fact about an asset at a point in time: its content, checksum, metadata and lifecycle. Its version string is yours and never changes. |
| `viewer` | the read-only role. |
