# Community and Commercial

This repository is the Community edition of AI Asset Hub, under Apache-2.0.
A Commercial package exists separately. This page explains where the line
between them sits and why, using only what the repository itself states. The
authoritative, generated list of Commercial operations is
[Editions](../EDITIONS.md).

## The principle

The edition module, `backend/app/core/edition.py`, states it in one line:
gate on organisational scale, never on capability. It names what must never be
gated: security primitives, provenance verification, the core object model,
and the SDK.

In practice:

| Community (this repository) | Commercial (separate package) |
|---|---|
| the seven-family catalogue with versions, lifecycle, archive, restore and purge | organisation and project administration, isolation, membership, budgets and quotas |
| content custody, SHA-256 verification, Ed25519 receipts and public-key verification, module signatures and SBOMs | cross-tenant governance and grants, legal holds, retention policies, catalogue approval workflow |
| one-hop lineage, append-only audit, role-based access, bearer tokens and API keys | SCIM provisioning, OIDC and SAML single sign-on, LDAP directory sync |
| keyword and optional semantic search, discovery, analytics | integration sources and outbound mirroring to MLflow, Hugging Face and Harbor |
| one storage backend per deployment (S3-compatible or Azure Blob), the storage adapter contract | per-tenant or per-asset placement across several backends |
| the REST API, the Python SDK and `ahub` CLI, the web interface | evaluation runs, experiment tracking, compliance packs, PDF and CEF exports, audit forwarding to a SIEM, whole-graph lineage, audit pruning, runtime observability reports |

Community is single-tenant. It does not isolate organisations or projects, and
it must not be deployed on the assumption that it does: a write carrying
`project_id` is refused, and the tenancy seam in `backend/app/core/tenancy.py`
returns unrestricted predicates when no Commercial package is loaded.

## How the boundary works

The public API describes 298 documented operations. In Community, 209 of them
work and 89 are Commercial ([measured report](../MEASURED-REPORT.md)). The 89
are listed in `COMMERCIAL_ROUTE_MANIFEST` (`backend/app/core/commercial_routes.py`)
and are registered as stubs that return:

```json
{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}
```

with HTTP 403. The operations stay visible in `/openapi.json`. That is a
deliberate choice over leaving them out:

- A 404 would be ambiguous: a client could not tell an edition boundary from a
  misspelt path or an older deployment.
- One client can be written against the whole API and fail in one predictable
  way on Community, instead of several unpredictable ones.
- Route tests compare the manifest and the schema in both directions, so a stub
  cannot silently disappear and an undocumented Commercial route cannot
  silently appear.

`EDITION=enterprise` alone changes nothing. The application then tries to
import `aihub_commercial`; if the package is missing, or its licence is not
valid, the stubs stay and keep answering 403
(`backend/app/core/commercial_plugin.py`). Community never imports the package
at all. Nothing in this repository installs it, vendors it or downloads it.

## Things that look Commercial but are not, and the reverse

- **Seeding the demo catalogue** is the same in both editions: the same
  `SEED_DEMO` flag and `POST /api/v1/demo/seed`.
- **The SAML and LDAP client libraries** are installed in the Community image
  because they are in `backend/requirements.txt`. Their presence enables
  nothing; the operations that would use them answer 403.
- **Settings for Commercial features** (`LICENSE_*`, `OIDC_*`, `SAML_*`,
  `AUDIT_SYSLOG_*` and others) exist in the `Settings` class and example files.
  Community code does not act on them; setting them does not turn anything on.
  [Configuration](../CONFIGURATION.md#commercial-only-settings) marks each one.
- **Choosing a storage backend** is Community, and so is writing a new adapter.
  Using several backends in one deployment is Commercial.
- **Organisation-shaped tables** exist in the Community schema so one database
  can serve either edition; no Community route writes them.

## What this means for you

- If you need one catalogue for one organisation, with custody, receipts,
  lineage and audit, Community is complete for that; it is not a trial.
- If you need isolation between organisations or projects, single sign-on, or
  compliance exports, Community does not provide them, and these documents do
  not describe how to obtain the Commercial package.
- A security report that reaches Commercial behaviour without the licensed
  package is in scope for [SECURITY.md](../../SECURITY.md).
