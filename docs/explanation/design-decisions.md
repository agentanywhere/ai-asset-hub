# Design decisions

The choices that shape the code, each with the reason the repository gives and
the price it pays. Where a decision is explained in a code comment or a
document, the source is named.

## Contents

- [The record](#the-record)
- [Custody](#custody)
- [Correctness of writes](#correctness-of-writes)
- [Security posture](#security-posture)
- [The edition boundary](#the-edition-boundary)
- [Storage](#storage)
- [Development and evidence](#development-and-evidence)

## The record

**Asset and version are separate.** An asset holds identity (name, owner,
tags); a version holds facts at a point in time (files, checksums, framework,
lifecycle). History is added, not rewritten: once a version leaves `draft`,
only its `changelog` and `metadata` can change, and the version string never
can. *Price:* correcting a published version means publishing a new one.

**Content kind is explicit.** `content_kind` says whether the Hub holds bytes
or only a pointer, so a version never implies custody it does not have.
*Price:* clients must handle six kinds instead of assuming "a file".

**Seven families, one router factory.** `backend/app/api/_asset_router.py`
builds list, read, write, archive, version, lifecycle and content routes for
every family from a config in `backend/app/api/asset_configs.py`, so the
behaviour is identical and a fix lands everywhere. Families differ only where
a hook says so (prompts have no content routes, modules have an approval
gate). *Price:* the factory is the largest file in the backend, and
family-specific behaviour hides in hooks.

**Every list is bounded.** All list endpoints paginate, with a maximum `limit`;
`backend/tests/unit/test_no_unbounded_lists.py` enforces it. *Price:* clients
must page.

## Custody

**The default custody mode follows asset type, not size.** Many upstream URIs
do not report a reliable size before transfer, so a size threshold could give
different answers for the same request. Asset type is stable and matches what a
residency statement is about ([user guide](../USER-GUIDE.md#custody-modes)).
*Price:* a small model is still fetched, and a large prompt is not.

**Receipts verify against a published key, not the server.** The signature is
Ed25519 over `sha256:<hex>`, with its own key, separate from the JWT secret;
the verifier needs only the receipt and `/.well-known/hub-keys`. This keeps
custody evidence checkable by someone who does not trust the Hub's API.
*Price:* receipts depend on the key document staying available and on careful
key rotation.

**Refuse rather than guess.** A custody ingest with an unknown size is refused
when a storage quota applies, instead of starting an unbounded transfer; a
custody request for a scheme the worker cannot fetch keeps a pointer and says
so, instead of inventing another storage path ([user guide](../USER-GUIDE.md#what-custody-refuses-to-do)).
*Price:* more requests fail loudly.

**Deterministic object keys.** A URI ingest always writes
`custody/{type}/{version_id}/blob`, so a retry overwrites rather than orphaning
a second object.

## Correctness of writes

**Commit before responding.** `CommitBeforeResponseRoute`
(`backend/app/core/unit_of_work.py`) commits inside the handler. Its docstring
records the bug this fixed: a 201 for a row that the creator's next request
could not yet see, and commits that failed after the client had been told they
succeeded. *Price:* every route uses the custom route class, which is easy to
forget for routes declared outside a router; `backend/app/main.py` sets it on
the application router for that reason.

**Audit in the same transaction.** Catalogue changes and their audit events
commit or fail together. Login, lockout and verification auditing are the
exceptions: an audit failure there must not lock people out or fail a
read-only check. *Price:* an audit-table problem
stops catalogue writes.

**Migrations are the only schema source.** The container runs
`alembic upgrade head` and a schema check before serving; the application
does not call `create_all` outside tests, because `create_all` omits CHECK
constraints and leaves `alembic_version` empty. *Price:* a broken migration
stops the API from starting.

## Security posture

**Refuse to start with shipped secrets, and name all of them.**
`backend/app/core/startup_checks.py` collects every offender before refusing,
so an operator fixes them in one pass. The escape hatch,
`ALLOW_INSECURE_DEFAULTS`, is explicit and logged. *Price:* a new deployment
must set several values before its first successful start.

**Fail closed on revocation.** If Redis cannot confirm that a bearer token was
not revoked, the request gets HTTP 503 rather than access
(`backend/app/core/security.py`). *Price:* Redis becomes part of the
authentication path.

**Never gate a security primitive.** The edition line is about organisational
scale; verification, signatures and the object model stay in Community
(`backend/app/core/edition.py`).

## The edition boundary

**Commercial routes answer 403, not 404.** The operations stay in the schema
and refuse in one predictable way, so one client works against both editions
and nobody confuses a boundary with a typo
([Community and Commercial](community-and-commercial.md)). *Price:* the
Community schema advertises 89 operations it will not perform.

**One narrow plugin seam.** `backend/app/core/commercial_plugin.py` loads one
named package for one edition under one licence check, and Community never
imports it. It is not a general plugin API ([extension seams](../EXTENDING.md)).

## Storage

**Seven storage operations, matching the original call sites.**
`backend/app/core/storage/base.py` defines exactly what the historical MinIO
module exposed, binds the bucket at construction, and translates vendor errors
into one taxonomy ([extension seams](../EXTENDING.md#the-storage-backend-contract)).
*Price:* a backend that wants per-call buckets needs a protocol change.

## Development and evidence

**Disjoint ports.** The development stack (9000, 9001, 9010, 9432), the test
stack (19000, 19001 and neighbours) and the coverage stack (19532, 19110, 16380,
10000) can run on one machine at once
([Docker and Compose](../DOCKER.md)).

**Generated documents with drift checks.** The API reference and the edition
guide are generated from code, and CI fails if they drift; the documentation
checker does the same for links, the map, configuration and SDK calls.

**Floors only go up.** Unit-count and coverage floors are raised only after a
fresh measurement and never lowered ([CONTRIBUTING.md](../../CONTRIBUTING.md#mechanical-invariants)).

**Pinned infrastructure images.** Postgres is the Debian image so `initdb` has
working locales; the object store is SeaweedFS (Apache-2.0, an image its
project publishes for anonymous pulls), which replaced a community build of the
MinIO server once MinIO, Inc. stopped serving public server images; Redis is pinned to a 7.2 release, with the licence note in `NOTICE`
([Docker and Compose](../DOCKER.md#tags-and-pinning)).
