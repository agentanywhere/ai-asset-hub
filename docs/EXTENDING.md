# Extending AI Asset Hub

Two seams in this codebase are designed to be extended from outside: the
object-storage backend contract, and the commercial plugin seam. Everything
else is ordinary code that you are welcome to fork, but that carries no
stability promise.

This page describes what each seam guarantees, what it deliberately does not,
and how we decide whether a given piece of work belongs in this repository at
all.

## Contents

- [The storage backend contract](#the-storage-backend-contract)
- [The commercial plugin seam](#the-commercial-plugin-seam)
- [Other places you can extend without forking](#other-places-you-can-extend-without-forking)
- [Third-party implementations: what we will and will not promise](#third-party-implementations-what-we-will-and-will-not-promise)
- [What belongs in core, and what does not](#what-belongs-in-core-and-what-does-not)

## The storage backend contract

`backend/app/core/storage/base.py` defines a seven-operation `Protocol` that every
object-storage adapter satisfies. Three implementations ship: `S3Backend` for the
S3 API family (SeaweedFS, MinIO, Ceph, Cloudflare R2, Wasabi, AWS S3),
`AzureBlobBackend` for Azure Blob Storage, and `FilesystemBackend` for a local
directory on one node ([design](explanation/filesystem-backend.md)).

```python
@runtime_checkable
class StorageBackend(Protocol):
    def put_object(self, object_key, data, size,
                   content_type="application/octet-stream",
                   *, kms_key_reference=None) -> None: ...

    def put_object_streaming(self, object_key, data, *,
                             content_type="application/octet-stream",
                             part_size=None,
                             kms_key_reference=None) -> tuple[int, str]: ...

    def get_presigned_download_url(self, object_key, expires_seconds=None) -> str: ...
    def get_presigned_upload_url(self, object_key, expires_seconds=None) -> str: ...
    def stat_object(self, object_key) -> tuple[int, str | None]: ...

    def iter_object_chunks(self, object_key, *, chunk_size=8*1024*1024,
                           offset=0, length=None) -> Iterator[bytes]: ...

    def remove_object(self, object_key) -> None: ...
```

Seven operations, and no more. That number is not an aspiration, it is a
measurement: it is exactly what the historical flat MinIO module exposed, and
the protocol was written to match those call shapes rather than to invent a
tidier API that every existing call site would then have to be rewritten
against.

### Four decisions the contract makes for you

**The bucket is instance state, not a parameter.** None of the seven operations
takes a bucket or container argument. An adapter binds its target at
construction. A per-call `bucket=` argument would also have made per-asset
placement possible, but it would have changed every signature and forced every
call site to learn about buckets. Callers that need a different target obtain a
different backend instance instead.

**`ensure_bucket` is not part of the protocol.** The S3 adapter creates a bucket on
demand and swallows the failure with a warning; Azure containers have different
provisioning APIs and different failure modes. Adapters may ensure their target
exists privately before a write. Do not assume a protocol-level ensure, and do
not add one.

**Vendor errors never escape.** Call sites must not branch on the S3 client's `S3Error`
or an Azure SDK exception. Translate into the shared taxonomy:

| exception | when |
|---|---|
| `StorageError` | base class for everything below |
| `StorageObjectNotFoundError` | the key does not exist; also subclasses `FileNotFoundError` |
| `StorageAuthorizationError` | credentials rejected, or the operation is forbidden |
| `StorageUnavailableError` | unreachable, timed out, temporarily unable |
| `StorageConfigurationError` | bad endpoint, credential shape, KMS setting, bucket name |
| `StorageBackendNotRegisteredError` | no factory under the requested name |

`StorageObjectNotFoundError` inherits from `FileNotFoundError` on purpose, so
that call sites written against the old flat module keep working unchanged.

**Missing-object deletes may succeed quietly.** `remove_object` is allowed to
log and return when the object is already gone, because that is what today's
S3 helper does. Authorisation, availability and configuration failures must
still raise.

### Registering a backend

```python
from app.core.storage.registry import register_storage_backend, get_storage_backend

register_storage_backend("gcs", GcsBackend)          # a class works as a factory
register_storage_backend("ceph", lambda: S3Backend(bucket="assets"))

backend = get_storage_backend()        # deployment default, "s3"
backend = get_storage_backend("gcs")   # explicit
```

The factory is called on every resolution, so it can return a fresh instance or
a cached one, whichever suits. Registering an empty name or a non-callable
raises `StorageConfigurationError`. Asking for an unregistered name raises
`StorageBackendNotRegisteredError`, and the message lists the names that *are*
registered, which is usually enough to diagnose an import-order problem on its
own.

`DEFAULT_STORAGE_BACKEND_NAME` is `"s3"`. Read that as the protocol family, not
as any one product. A deployment selects its default with
`DEFAULT_STORAGE_BACKEND`.

### Writing an adapter

1. Implement the seven methods.
2. Translate every vendor exception into the taxonomy.
3. Bind bucket or container in `__init__`.
4. Return `(byte_size, sha256_hex)` from `put_object_streaming`; the Hub relies
   on that digest for the checksum and, on the custody path, for the signature.
5. Honour `None` for `expires_seconds`, `part_size` and `chunk_size` by
   applying your own default rather than failing.
6. Register the factory at import or at startup.
7. Test it against the shared matrix. `scripts/run_storage_matrix.sh` and
   `backend/tests/integration/test_storage_backend_matrix.py` exercise both
   shipped adapters against real services; Azurite gives you an Azure Blob
   emulator with no cloud account.

`runtime_checkable` means `isinstance(x, StorageBackend)` will confirm the
method names exist. It does not check signatures. Passing that check is not the
same as satisfying the contract.

### Where placement stops being Community

`backend/app/core/storage/placement.py` resolves the effective backend, bucket and
region for a version. If a version's placement fields are null, it uses the
deployment default and that adapter's configured bucket or container, which is
the Community case and works everywhere.

Asking for something *other* than the deployment-wide default calls
`require_multi_backend_orchestration()`, which is a Commercial gate and answers
HTTP 403 in this edition.

The line is worth stating precisely, because it is easy to get wrong in both
directions. Choosing which backend the whole deployment uses is Community, and
so is writing a new adapter for a backend nobody has implemented yet.
Orchestrating several backends inside one deployment, with per-asset placement
or per-tenant storage isolation, is Commercial. Your adapter is not restricted;
the multi-backend routing that would let one Hub use it *alongside* another one
is.

Note also that `resolve_storage_placement` only knows how to re-bind a bucket
or region for the two shipped adapters. A third-party backend asked for an
explicit bucket or region raises:

```text
storage backend 'gcs' does not support bucket or region placement
```

That is a real limit of the current code, not a policy. If you need it, the
honest fix is a small protocol addition, discussed first.

## The commercial plugin seam

`backend/app/core/commercial_plugin.py` is a single, narrow, documented extension
point. It exists so that paid capability can be added to a running Hub without
this repository containing any of it, and without Community depending on it.

```python
PLUGIN_PACKAGE = "aihub_commercial"
```

At startup, `activate_commercial_plugin(app, prefix=...)` does four things in
order and stops at the first that fails:

1. If `settings.edition != "enterprise"`, records `reason: "community_edition"`
   and returns false. Community never even attempts the import.
2. Imports `aihub_commercial`. A `ModuleNotFoundError` naming exactly that
   package records `reason: "plugin_missing"`, logs an informational line and
   returns false. A `ModuleNotFoundError` naming anything else is re-raised,
   because a broken dependency inside an installed plugin must not be
   misreported as an absent plugin.
3. Calls `plugin.license_status()`. An invalid licence logs a warning and
   returns false.
4. Calls `plugin.register(application, prefix=prefix)`.

So a plugin package must provide `license_status()`, `register(app, *, prefix)`,
`require_valid_license_if_enforced()`, `start_services()` and `stop_services()`.
The last two are awaited from the application lifespan.

Whatever the plugin does not claim, the public core answers. `backend/app/main.py` snapshots the
route set before activation, diffs it afterwards to see what the plugin claimed,
and calls `register_commercial_route_stubs` for everything in
`COMMERCIAL_ROUTE_MANIFEST` that is still unclaimed. Those stubs return HTTP
403 with an edition message. That is why a Community Hub gives a clear refusal
on 89 operations rather than 89 ambiguous 404s, and why the same client code
works against both editions.

**This seam is not a general-purpose plugin API.** There is one package name,
it is checked against one edition, and it is gated on one licence. If you want
to add your own routes, add a router. If you want to change core behaviour,
fork or send a pull request. Do not publish a package called `aihub_commercial`.

## Other places you can extend without forking

- **Storage backends**, as above.
- **Outbound webhooks.** Module lifecycle events and product notifications
  post to configured URLs (`MODULE_WEBHOOK_URL`,
  `PRODUCT_NOTIFICATIONS_WEBHOOK_URL`), each signed with an HMAC secret.
  Evaluation callbacks (`EVAL_WEBHOOK_URL`) belong to evaluation runs, which
  are Commercial, and `ALERTMANAGER_WEBHOOK_URL` is not read by Community code.
  Receiving them is described in
  [Extend the Hub](how-to/extend-the-hub.md#receive-webhooks).
- **Audit forwarding.** Community records every audit event in Postgres and
  calls a forwarding hook (`backend/app/core/siem_audit.py`) that does nothing
  unless the Commercial package is installed; `AUDIT_SYSLOG_HOST` and
  `AUDIT_SYSLOG_PORT` are not read by Community code. To feed your own SIEM
  from Community, poll `GET /api/v1/audit/events`.
- **OpenTelemetry and Prometheus.** Set `OTEL_EXPORTER_OTLP_ENDPOINT` or
  `PROMETHEUS_METRICS_ENABLED=true`; the metrics endpoint requires a bearer
  token from `METRICS_TOKEN`.
- **The REST API and the SDK.** 207 Community operations, a Python client and
  the `ahub` CLI under `sdk/python`. Most integrations belong here rather than
  inside the Hub.

## Third-party implementations: what we will and will not promise

**Promised.** The `StorageBackend` protocol, the storage exception taxonomy,
the registry functions, the plugin seam's function signatures, the
`COMMERCIAL_ROUTE_MANIFEST` shape, and the REST API under `/api/v1`. Treat
these as compatibility surfaces: propose changes openly, test existing
implementations, and record an accepted break in `CHANGELOG.md`.

**Not promised.** Anything under `backend/app/core/` that is not listed above, database
schemas and migrations, internal function signatures, the frontend's internal
components, and the shape of test helpers. We rename these when it improves the
code.

**Explicitly discouraged.** Monkey-patching `app.core.*` at import time,
importing private helpers, depending on the row layout of a table, relying on
undocumented response fields, and shipping a package under a name this codebase
looks for.

If you maintain a third-party backend, please pin a Hub version, run the
storage matrix against each upgrade, and tell us it exists. A seam with known
users gets treated more carefully than a seam without.

## What belongs in core, and what does not

We say no to most feature requests, so it is only fair to publish the test.
Something belongs in this repository when **all** of these hold:

1. **It serves the majority.** A registry feature most deployments would use,
   not one organisation's workflow.
2. **It cannot live outside.** If a webhook, an SDK script or an external
   service does the job, that is the better answer, because it is one less
   thing coupled to our release cycle.
3. **It does not weaken an invariant.** Community must boot without the
   Commercial package. The route seams and their 403s must survive. Community
   must not be represented as tenant-isolated, and a composed deployment's
   isolation seam must hold. Custody verification must use published keys,
   never server-local key material. Test and coverage floors move up, never
   down.
4. **It carries its own evidence.** Tests for the behaviour, and a measurement
   if it claims performance or coverage.
5. **It adds no hidden dependency.** No telemetry, no phone-home, no credential
   in a default, no network call a reader would not expect from the code.

It belongs **outside** when it is deployment-specific glue, an integration with
one vendor's product, an alternative user interface, a workflow layer, or a
policy engine. Those are better as separate projects that talk to the API,
where they can move at their own pace.

It is **Commercial rather than Community** when it is about organisational
scale: multi-organisation administration, cross-tenant governance, identity
provisioning at enterprise scale, and compliance exports. It is never
Commercial because it is a security primitive or a core object-model
capability. That principle is in `backend/app/core/edition.py` and a pull request that
moves a security feature behind the gate will be declined.

Read [../CONTRIBUTING.md](../CONTRIBUTING.md) before opening a pull request,
and open an issue before building anything large. A conversation costs less
than a rejected branch.
