# Extend the Hub

**Goal:** add behaviour without waiting for a release: a new object-storage
backend, a receiver for the Hub's webhooks, or an integration that respects the
Community and Commercial boundary.

**Prerequisites:** a development checkout and the backend requirements. Read
[Extension seams](../EXTENDING.md) for the full contracts and the compatibility
promises; this page is the task recipe.

Most integrations do not need to touch the Hub at all: the REST API and the
Python SDK cover the catalogue. Change the Hub itself only when that is not
enough.

## Add an object-storage backend

1. Write a class that implements the seven operations of `StorageBackend` in
   `backend/app/core/storage/base.py`: `put_object`, `put_object_streaming`,
   `get_presigned_download_url`, `get_presigned_upload_url`, `stat_object`,
   `iter_object_chunks` and `remove_object`.
2. Bind the bucket or container in `__init__`; no operation takes one.
3. Return `(byte_size, sha256_hex)` from `put_object_streaming`. The Hub uses
   that digest as the content checksum and, on the custody path, signs it.
4. Translate every vendor exception into the classes in
   `backend/app/core/storage/base.py` (`StorageObjectNotFoundError`,
   `StorageAuthorizationError`, `StorageUnavailableError`,
   `StorageConfigurationError`).
5. Register it under a name:

   ```python
   from app.core.storage.registry import register_storage_backend

   register_storage_backend("gcs", GcsBackend)
   ```

   There is no configuration-driven loader, so the module that calls
   `register_storage_backend` must be imported by the application. In practice
   that is a small change in your copy of the code.
6. Select it for the whole deployment with `DEFAULT_STORAGE_BACKEND=gcs`.
7. Test it against the shared contract:
   `backend/tests/integration/test_storage_backend_matrix.py` and
   `scripts/run_storage_matrix.sh` exercise the two shipped adapters, and are
   the model for yours.

**Check:** with the new backend selected, upload a file to a version and run
`POST …/content/verify`; it returns `"ok": true` and `"checksum_match": true`.

**Limits:** choosing one backend for the deployment is Community. Placing
different assets on different backends, or a bucket or region per version, is
Commercial and answers HTTP 403. A third-party backend asked for an explicit
bucket or region raises
`storage backend 'gcs' does not support bucket or region placement`.

## Receive webhooks

The Hub posts JSON to URLs you configure. Each post carries an HMAC-SHA256 of
the raw body in `X-Hub-Signature-256: sha256=<hex>` when a secret is set.

| variable | events |
|---|---|
| `MODULE_WEBHOOK_URL`, `MODULE_WEBHOOK_SECRET` | `module_version.pending_approval`, `module_version.package_uploaded`, `module_version.approved`, `module_version.rejected`; the event name is also in `X-AIHub-Event` |
| `PRODUCT_NOTIFICATIONS_WEBHOOK_URL`, `PRODUCT_NOTIFICATIONS_WEBHOOK_SECRET` | product notifications; in Community, `http.forbidden_spike` when one client reaches `PRODUCT_NOTIFICATION_403_THRESHOLD` HTTP 403 responses within `PRODUCT_NOTIFICATION_403_WINDOW_SECONDS`, at most once per `PRODUCT_NOTIFICATION_403_COOLDOWN_SECONDS` |

1. Run a receiver reachable from the API. Its address must not be private,
   loopback or link-local; the Hub checks it before every post.
   `URL_GUARD_ALLOW_PRIVATE=true` relaxes that for the module webhook, not for
   product notifications.
2. Set the URL and a long random secret in the API's environment and restart.
3. In the receiver, recompute `hmac.new(secret, raw_body, sha256).hexdigest()`
   and compare it with the header using a constant-time comparison before
   trusting the body.

`docker/webhook_receiver.py` is the small receiver the test stack uses; read it
for the shape of a request.

**Check:** publish a module version (`POST /api/v1/modules/{id}/versions`); the
receiver gets `module_version.pending_approval`.

**Limits:** delivery is one attempt with a 15-second timeout. A failure is
logged as a warning and not retried, so do not use webhooks as your only
record; the audit log is the record.

## Work with the edition boundary

Community registers every Commercial operation as a stub that answers HTTP 403
with `{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}`.
An integration should treat that response as "not available here", not as a
permission problem:

1. Ask the Hub which edition it runs: `GET /api/v1/edition` returns `edition`
   (`community` or `enterprise`), and every response carries an
   `X-AIHub-Edition` header.
2. Before calling an operation, check whether it is Commercial: it is in the
   generated list in [Editions](../EDITIONS.md#commercial-operations-89), and
   in `COMMERCIAL_ROUTE_MANIFEST` in `backend/app/core/commercial_routes.py`.
3. Handle 403 with that exact `detail` as an edition refusal; handle 403
   `Insufficient permissions` as a role problem.

The Commercial plugin seam in `backend/app/core/commercial_plugin.py` loads one
package, `aihub_commercial`, and only when `EDITION=enterprise`. It is not a
general plugin API. Do not publish a package under that name; to add your own
routes, add a router in your copy of the code or, better, build outside the Hub
against the API.

**Check:** `curl -i -s "$HUB/api/v1/enterprise/organizations"` on Community
returns `HTTP/1.1 403` and the edition body above.

## Related

- [Extension seams](../EXTENDING.md), the contracts and what belongs in core
- [Community and Commercial](../explanation/community-and-commercial.md)
- [Contributing](../../CONTRIBUTING.md) if the change belongs upstream
