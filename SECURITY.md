# Security policy

## Reporting a vulnerability

Do not open a public issue, discussion or pull request for a suspected vulnerability.

Report privately through the repository's GitHub Security Advisory facility:

<https://github.com/agentanywhere/ai-asset-hub/security/advisories/new>

That route creates a private thread visible only to you and the maintainers. It is the only channel we monitor for embargoed reports.

A useful report contains the affected version or commit, the edition and configuration you ran (`EDITION`, `TENANT_ISOLATION_MODE`, storage backend, whether any optional plugin was installed), reproduction steps a maintainer can follow on a clean checkout, the concrete attacker gain, and any mitigation you have already found.

Never put live credentials, personal data or client-confidential material in a report. Use synthetic examples. If a real secret has already leaked, rotate it first and tell us that you have, without pasting it.

We acknowledge a complete report within **five working days**. Assessment time after that depends on severity and on how reliably the issue reproduces; we will tell you what we find rather than leave the thread silent. Reporters are credited by name or handle in the release notes for the fix unless they ask us not to be.

## What counts as a security bug

Five classes matter most here, because each one gives an attacker something concrete that the product otherwise promises they cannot have.

**Custody-receipt forgery.** The Hub signs `sha256:<hex>` for stored content with an Ed25519 key and publishes the verification key at `/.well-known/hub-keys`. An attacker gains the ability to hand someone tampered bytes that still verify, or to replay a valid signature onto a different object, and the receipt stops being evidence. Anything that lets a signature validate over content it was not issued for belongs here, as does anything that lets an unprivileged caller cause the Hub to sign a checksum it did not compute itself.

**Edition-gate bypass.** A Community build registers stable route seams for Commercial capabilities and refuses them with HTTP 403 (`backend/app/core/edition.py`, `backend/app/core/commercial_routes.py`). An attacker gains paid functionality without the licence: organisation administration, cross-tenant governance, SCIM provisioning, compliance exports. Any request shape that reaches commercial behaviour, or leaks a commercial response body, without `EDITION=enterprise` and an installed valid plugin belongs here.

**Tenant isolation bypass.** Community is a single-tenant deployment and does not promise organisation or project isolation. In a composed Commercial deployment, the public core applies the installed plugin's predicates through `backend/app/core/catalog_access.py` and `backend/app/core/tenancy.py`. A flaw in that public seam can give an attacker another organisation's or project's assets, versions, audit events or lineage edges: listing them, reading them, changing them, or inferring their existence through counts, facets, error messages or search results. Report a bypass here when it is in the public seam; a defect confined to `aihub_commercial` belongs with that package.

**Presigned-URL scope escape.** Content upload and download can be brokered through presigned object-storage URLs with a configured TTL (`CONTENT_PRESIGN_UPLOAD_TTL_SECONDS`, `CONTENT_PRESIGN_DOWNLOAD_TTL_SECONDS`). An attacker gains object-storage reach beyond the single object the URL was minted for: reading a sibling key, writing over an existing blob, or using a URL after its window closed. Anything that widens a presigned grant, or that lets a caller mint one for an object they may not otherwise touch, belongs here.

**Revoked or expired credential acceptance.** Logout, token revocation (`backend/app/core/token_revocation.py`) and API-key deletion are meant to end access immediately. An attacker gains continued authenticated access with a credential the owner believes is dead: a token used after logout, a revoked JWT still honoured by some code path, a deleted API key that still authenticates, or a password reset that does not invalidate live sessions.

Outside those five, we still want to hear about server-side request forgery past `backend/app/core/url_guard.py`, authentication or role-check gaps in `backend/app/core/security.py`, injection through catalogue filters or search parameters, audit records that can be suppressed or forged, and secrets that reach logs, API responses or the OpenAPI document.

## Out of scope

These are known, deliberate and documented. A report that only restates one of them will be closed with a pointer back here.

- **Shipped development defaults.** `docker-compose.yml`, `.env.example` and `docker-compose.test.yml` carry non-production values on purpose: `minioadmin`, `admin-change-me`, `demo-change-me`, `aihubtest-minio-secret` and the deterministic Ed25519 fixture `HUB_SIGNING_KID=aihub-test-2026`. They exist so a clone boots without setup. `validate_runtime_configuration` in `backend/app/core/startup_checks.py` refuses shipped defaults and `CHANGE_ME`-prefixed values unless `DEBUG`, `TESTING` or `ALLOW_INSECURE_DEFAULTS` is set, and the production compose leaves `ALLOW_INSECURE_DEFAULTS=false`. Finding these values in the repository is not a finding.
- **`ALLOW_INSECURE_DEFAULTS=true`.** This is the documented local-development escape hatch. Consequences of enabling it in production are the operator's.
- **`DEMO_MODE=true` publishing demo credentials.** When demo mode is on, `GET /api/v1/edition` returns the demo account's password to unauthenticated callers. That is the intended behaviour, it is annotated in `docker-compose.prod.env.example`, and the account is a viewer with disposable data. Production defaults to `DEMO_MODE=false`.
- **`URL_GUARD_ALLOW_PRIVATE=true` reaching private address space.** The URL guard blocks private and link-local targets by default; this flag is an explicit operator opt-out for closed networks.
- **Anything that requires an administrator you already trust.** An admin can seed demo data, purge assets, mint API keys and change roles. Abuse of granted admin power is not a vulnerability. The same applies to a hostile operator configuration or a hostile plugin the operator chose to install.
- **The separately distributed Commercial package.** Issues in `aihub_commercial`, or reachable only with `EDITION=enterprise` and that package installed, go to that package's support channel. A Community report should say whether it reproduces with `EDITION=community` and no plugin present.
- **Third-party images we reference but do not redistribute.** Postgres, SeaweedFS, Redis, Azurite, Keycloak, MailHog and MLflow are pulled from their own registries at run time. Report upstream, and tell us if a pinned tag needs moving.
- **A malicious or misconfigured object store.** The Hub trusts the configured S3-compatible or Azure Blob service to enforce its own credentials and return the object named by a key. Custody verification detects bytes that no longer match a recorded checksum, but it cannot make a hostile storage administrator honest or prove that an external reference was acquired lawfully.
- **Declared catalogue metadata and heuristic discovery.** The Hub records provenance, licences, tags and external URIs supplied by publishers; it does not independently prove those declarations. Search ranking, embedding similarity and URL/content-type inference are discovery aids, not security classifiers or legal validation.
- **Deployment concerns the operator owns.** The compose files publish plain HTTP on localhost for local use. TLS termination, network policy, WAF rules, security headers at the edge and secret storage belong to the deployment, not to this repository.
- **Resource exhaustion from hostile or oversized input beyond configured limits.** Rate limits are configurable (`RATE_LIMIT_*`, default 600 requests per minute per authenticated principal) and object storage is bounded by an organisation quota only when `max_artifact_storage_bytes` is set. An authenticated caller who stays within an operator's chosen request and storage budgets can still consume that capacity; configure those limits for the threat model.
- **Known non-secret fixtures.** Credentials and signing material under `backend/tests/`, `docs/qa/` and `.aihub-test/` are synthetic test fixtures. Scanner output that identifies only those published fixtures is not a secret leak. Reports naming a concrete vulnerable dependency, reachable weakness or real credential exposure remain welcome even when first found by an automated scanner.

## Supported version

Security fixes are made on the **latest release of the default branch only**. There is no long-term-support line and no backport programme yet; if one is introduced, this section will say so and name the supported tags. Please confirm that a report reproduces against the current default branch before filing.
