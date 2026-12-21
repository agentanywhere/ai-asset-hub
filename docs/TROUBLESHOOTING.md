# Troubleshooting

Each entry below is a symptom you can actually observe, the cause behind it,
and the next thing to do. They are ordered roughly by when you are likely to
meet them: bringing the stack up, then signing in and using it, then custody,
then running the gates.

## Contents

- [Bringing the stack up](#bringing-the-stack-up)
- [Readiness, database and object storage](#readiness-database-and-object-storage)
- [Authentication](#authentication)
- [Using the Hub](#using-the-hub)
- [Custody and keys](#custody-and-keys)
- [Tests and gates](#tests-and-gates)
- [Still stuck](#still-stuck)

The first three commands are almost always:

```sh
docker compose ps
docker compose logs api --tail 100
curl -s http://localhost:9001/api/health/ready
```

## Bringing the stack up

### The demo never becomes healthy

**Symptom.** `make demo` returns, but `http://localhost:9000` does not load, or
`docker compose ps` shows a container as `starting` or `unhealthy` and it stays
that way.

**Cause.** Almost always one of three things: a port already in use, not enough
memory given to Docker, or the API waiting on a dependency that failed first.
The API waits for Postgres and Redis to be healthy; the frontend starts as soon
as the API container exists, so a database problem can look like a frontend
that loads but cannot do anything.

**Next step.** Look at the dependency chain from the bottom up rather than at
the frontend.

```sh
docker compose ps
docker compose logs db seaweedfs api frontend --tail 100
```

Read the first container that is not healthy and ignore the rest, because the
others are usually just waiting on it. Then:

```sh
make down
make demo
```

### Ports are already in use

**Symptom.** `Bind for 0.0.0.0:9000 failed: port is already allocated`, or the
stack starts but you reach somebody else's application.

**Cause.** The development compose file publishes four host ports: **9000** for
the frontend, **9001** for the API, **9010** for the S3 API (SeaweedFS) and **9432**
for PostgreSQL. Another project, or a previous run of this one, holds one of
them.

**Next step.** Find the holder, then either stop it or move the Hub.

```sh
lsof -nP -iTCP:9000 -sTCP:LISTEN
lsof -nP -iTCP:9001 -sTCP:LISTEN
lsof -nP -iTCP:9432 -sTCP:LISTEN
```

If a previous run is the culprit, `docker compose down` clears it. To move the
Hub instead, change the host side of the mapping in `docker-compose.yml`, and
update `API_PUBLIC_URL`, `FRONTEND_BASE_URL` and `CORS_ORIGINS` in the `api`
service to the new browser-facing addresses. See [DOCKER.md](DOCKER.md).

### The API refuses to start on configuration

**Symptom.** The API container exits, and its log ends with:

```text
Refusing to start with insecure or incomplete configuration: ADMIN_PASSWORD, SECRET_KEY.
Set production values via environment variables, or set ALLOW_INSECURE_DEFAULTS=true
only for local development.
```

**Cause.** This is deliberate, not a bug. `backend/app/core/startup_checks.py` collects
every offending variable at once and refuses rather than booting with a
placeholder. A value still starting with `CHANGE_ME`, a permissive CORS
configuration combined with credentials, or `DEMO_MODE` left on in a
production-shaped configuration will all land here.

**Next step.** Set real values. The message names every offender in one go, so
fix them all before restarting. `ALLOW_INSECURE_DEFAULTS=true` exists for local
development and nothing else; if you find it set on a shared host, that is the
finding.

### The API cannot write its signing keystore

**Symptom.** Startup fails with `Hub signing keystore directory /app/.aihub is
not writable by uid=…`.

**Cause.** When `HUB_SIGNING_KEY_B64URL` and `HUB_PUBLIC_KEY_B64URL` are unset,
the API generates a signing key on first boot and must persist it. A Docker
named volume mounted over `/app/.aihub` that was created root-owned blocks
that write.

**Next step.** Either supply the key material through the environment, which is
what a real deployment should do, or correct the volume ownership on the host
and recreate it. The image creates `/app/.aihub` owned by the API user
(uid 10001), so a fresh named volume inherits that ownership. Key generation is
in [Sign and verify custody receipts](how-to/sign-and-verify-custody-receipts.md#1-generate-a-signing-key).

### Migrations fail on a reused database

**Symptom.** Alembic errors on startup, or tables exist but `alembic_version`
is empty and constraint-related tests fail.

**Cause.** A volume left over from an older schema, or a database created with
`create_all` rather than by migration. `create_all` omits CHECK constraints and
leaves the version table empty, which breaks content-block integrity checks and
migration round-trips.

**Next step.** In local development, discard the volume and start clean:

```sh
docker compose down -v
make demo
```

**Never do this in production.** `-v` removes the PostgreSQL and object-store volumes
and every asset in them. On a real deployment, take a backup, then run
`alembic upgrade head` against the existing database and read the failing
revision.

## Readiness, database and object storage

### `/api/health` is fine but `/api/health/ready` returns 503

**Symptom.** `curl http://localhost:9001/api/health/ready` returns HTTP 503
with `{"detail":"database_unavailable"}`, while `/api/health` returns 200.

**Cause.** `/api/health` does not touch the database; `/api/health/ready` runs
`SELECT 1` and fails when Postgres is unreachable or refuses the credentials.
Neither endpoint checks the object store or Redis.

**Next step.** Check the `db` container (`docker compose ps db`,
`docker compose logs db`) and that `DATABASE_URL` matches the database's user,
password, host and name.

### The API cannot connect after I changed `POSTGRES_PASSWORD` or `MINIO_ROOT_PASSWORD`

**Symptom.** Authentication errors from Postgres or the object store in the API
log after a password change in `.env`.

**Cause.** The Postgres image applies its password only when it initialises an
empty data directory, so changing `POSTGRES_PASSWORD` against an existing volume
does not rotate anything; it only changes what the API sends. SeaweedFS reads
`MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` on every start, so for the object
store the usual cause is that only one of `seaweedfs` and `api` was recreated.

**Next step.** For Postgres, put the old value back, or change the password
inside the running service first and then update `.env`. For the object store,
`docker compose up -d --force-recreate seaweedfs api`. On a disposable
development stack, `docker compose down -v` starts again from empty volumes.

### The object store is unhealthy or uploads fail with `no free volumes`

**Symptom.** `seaweedfs` never reports healthy and the API waits on it, or
uploads fail and `docker compose logs seaweedfs` mentions no free or no
writable volumes.

**Cause.** SeaweedFS sizes its volume count from the free disk space under
`/data` when it starts. A nearly full disk leaves it no volume to write to.

**Next step.** Free disk space and restart `seaweedfs`. The development, test
and coverage stacks already use small volumes (`-master.volumeSizeLimitMB=256`);
the production file keeps the image default of 1024 MB.

### Uploads fail although the API is healthy

**Symptom.** Registration and listing work, but attaching content returns a
storage error.

**Cause.** The API cannot reach or authenticate to the object store: wrong
`MINIO_ENDPOINT`, `MINIO_ACCESS_KEY` or `MINIO_SECRET_KEY`, or the store is
down. At startup the API tries to create the bucket; an error reported by the
store there is logged as a warning, not raised, so the API can come up without
a working bucket.

**Next step.** Check `docker compose logs seaweedfs api` for the storage error and
compare the API's `MINIO_*` values with the store's credentials.

### A presigned URL is issued but the transfer fails

**Symptom.** `…/content/presign-upload` or `…/content/download-url` returns a
URL, but using it from your machine fails to connect or is refused.

**Cause.** Presigned URLs are signed for `MINIO_ENDPOINT`, which in the Compose
files is `seaweedfs:9000`, a name only containers on the Compose network can
resolve. A URL signed for one host does not work when presented to another.

**Next step.** Use `GET …/content/download` and `POST …/content/upload`, which
stream through the API, or publish the object store under a hostname both the
API and clients can reach and set `MINIO_ENDPOINT` to it. See
[Put the Hub behind TLS and a reverse proxy](how-to/put-behind-a-reverse-proxy.md#5-decide-how-clients-reach-object-storage).

## Authentication

### Sign-in says the API server could not be reached, or shows `Internal Server Error`

**Symptom.** The sign-in page says "The Hub's API server could not be reached
(HTTP 500)". Versions before this message existed showed a bare
`Internal Server Error` instead.

**Cause.** The browser talks to the frontend, which forwards `/api/v1` to the
API. That message means the frontend got no answer: the API container is not
running, it stopped during the request, or it took longer than 30 seconds. It
is not a wrong password; that is answered with `Incorrect email or password`.

On Windows, the usual reason is a clone with Windows (CRLF) line endings. The
API's start-up script then cannot run, and `docker compose logs api` shows
`exec /app/docker-entrypoint.sh: no such file or directory`. The repository now
pins LF line endings and the API image strips CRs from that script, so a fresh
clone builds correctly.

**Next step.**

```sh
docker compose ps
docker compose logs api --tail 100
```

If the API exited with the error above on a clone made before the fix, rebuild
it with `docker compose build api` and then run `make demo`, or clone again.

### Every request with a token returns 503

**Symptom.** HTTP 503 `Authentication revocation check unavailable` on any
request carrying `Authorization: Bearer` or the sign-in cookie.

**Cause.** The API checks every bearer token against a revocation list in
Redis, and refuses rather than admits the token when Redis cannot answer.

**Next step.** Check the `redis` container and `REDIS_URL`. API keys
(`X-API-Key`) do not use the revocation list and keep working.

### 401 `Not authenticated` with a token that worked a moment ago

**Symptom.** A previously valid bearer token is refused.

**Cause.** It expired (`ACCESS_TOKEN_EXPIRE_MINUTES`, default 60), it was
revoked by logout, the account's password was changed or reset (which revokes
every token issued before it), or `SECRET_KEY` changed, which invalidates every
token.

**Next step.** Sign in again. For long-running scripts, use an API key.

### Sign-in succeeds in the browser, then the next page asks again

**Symptom.** The login form accepts the password but you are sent back to
`/login`.

**Cause.** The `auth_token` cookie is marked `Secure` unless `DEBUG=true`, and
browsers do not keep it on a plain-HTTP origin other than localhost.

**Next step.** Serve the interface over HTTPS
([reverse proxy guide](how-to/put-behind-a-reverse-proxy.md)).

### Forgot-password says it worked but no email arrives

**Symptom.** `POST /api/v1/auth/forgot-password` returns `{"status":"ok"}`, and
nothing is delivered.

**Cause.** The route always answers the same way, so it cannot reveal which
accounts exist. Without `SMTP_HOST` it sends nothing and logs a warning.
`GET /api/v1/edition` shows `"smtp_configured"`.

**Next step.** Configure SMTP
([authentication guide](how-to/configure-authentication.md#6-enable-password-reset-email)),
and check that `FRONTEND_BASE_URL` is the address users open.

### The admin password in `.env` does not work

**Symptom.** You changed `ADMIN_PASSWORD`, restarted, and the new password is
refused.

**Cause.** The bootstrap admin is created only when no user with
`ADMIN_EMAIL` exists. Later changes to `ADMIN_PASSWORD` are ignored.

**Next step.** Set `ADMIN_PASSWORD_RESET=true` for exactly one restart, then
remove it.

## Using the Hub

### 403 `Insufficient permissions`

**Symptom.** HTTP 403 with `{"detail":"Insufficient permissions"}`.

**Cause.** Your role does not allow the operation. Viewers cannot write,
editors cannot purge or administer, and only admins can read the audit log or
manage API keys.

**Next step.** Check [Roles and permissions](reference/roles-and-permissions.md),
and use an account with the right role.

### A route returns 403 and mentions the Commercial Edition

**Symptom.**

```json
{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}
```

**Cause.** Working as intended. Eighty-nine operations are declared in
`COMMERCIAL_ROUTE_MANIFEST` and registered as documented refusals in Community,
so a client gets a clear reason instead of an ambiguous 404, and the same
client code works against both editions.

**Next step.** Nothing, unless you expected the operation to be Community.
Check [EDITIONS.md](EDITIONS.md) for where the line sits. The
Commercial package is distributed separately and is not installed by anything
in this repository.

### A write is refused with `project_id requires enterprise edition`

**Symptom.** HTTP 400 with that detail on an otherwise valid create.

**Cause.** Projects and organisation isolation are Commercial. In Community,
`backend/app/core/tenancy.py` has no plugin behind it and returns unrestricted
catalogue predicates, so a `project_id` on a write has nothing to resolve
against and is refused rather than silently ignored.

**Next step.** Drop `project_id` from the request. Do not deploy the Community
edition expecting tenant separation.

### Requests start returning 429

**Symptom.** HTTP 429 with a `Retry-After` header, most often on login or on a
burst of writes.

**Cause.** `backend/app/core/rate_limit.py` is enforcing a window. Failed logins are
rate limited on purpose, and a lockout is an audited event.

**Next step.** Wait for the interval in `Retry-After`. If a legitimate
integration is tripping it, raise the relevant limit in configuration rather
than disabling the middleware, and expect the audit trail to show the lockouts
either way.

### The catalogue already has assets I did not create

**Symptom.** After `make demo` or `docker compose up`, `GET /api/v1/models`
lists `finance-risk-model`, `demo-llm-13b` and `demo-embedding-small`, and the other
families hold similarly named rows. You did not POST them.

**Cause.** Community `.env.example` and development compose default
`SEED_DEMO=true`. The API plants that evaluation catalogue on boot. The
Settings default remains false; this repository turns the flag on in
environment files so a first clone has something to look at. If you deploy
that development compose (or copy `.env.example` unchanged) onto a host that
will hold real data, you get demo rows unless you set `SEED_DEMO=false`
*before* the first boot. The seed does not skip because genuine assets
already exist; it still inserts any demo name that is missing.

**Next step.** For evaluation, use the catalogue; [USER-GUIDE.md](USER-GUIDE.md#the-demo-catalogue)
lists every row. For a real deployment, set `SEED_DEMO=false` before the API
ever starts against that database. Production compose already defaults the
variable off.

### I set `SEED_DEMO=false` and the demo assets are still there

**Symptom.** `.env` now has `SEED_DEMO=false`, the API restarted, and
`finance-risk-model` is still in the list.

**Cause.** The flag only controls whether the next boot plants missing demo
names. It does not delete. PostgreSQL data lives in the named volume `pgdata`
and object bytes in `seaweedfsdata`. Restarting the API, or `docker compose down`
without `-v`, leaves both volumes intact.

**Next step.** Local evaluation only: from the repository root,
`docker compose down -v`, then start again with `SEED_DEMO=false`. That
destroys the volumes. Do not do it on a database you care about. There is no
"unseed" endpoint.

### Ingesting content from a URL is blocked

**Symptom.** `URL host address is blocked (private)`, or `URL host 'x' resolves
to blocked address 10.0.0.5 (private)`.

**Cause.** `backend/app/core/url_guard.py` resolves the host and refuses private,
loopback, link-local and reserved addresses before any fetch. This is
server-side request forgery protection, and it checks the resolved address, not
just the literal you typed, so a public hostname pointing at an internal
address is caught too.

**Next step.** Use a URL the Hub can reach that is not internal. For a
deliberately internal source in a controlled environment,
`URL_GUARD_ALLOW_PRIVATE=true` exists, and turning it on is a decision you own;
[SECURITY.md](../SECURITY.md) lists it as out of scope for that reason.

## Custody and keys

### `scripts/assert_hub_keys.py` refuses a generated development key

**Symptom.**

```text
hub-keys assertion failed: generated development kid is forbidden: hub-dev-abc123
```

**Cause.** No `HUB_SIGNING_*` values were configured, so the API generated a
key on first boot and published it under a `hub-dev-` identifier. The gate
refuses it because a key that appears at boot and disappears with the container
cannot anchor a receipt anybody else will check later.

**Next step.** Configure real key material and restart, then re-run the
assertion with `--expected-kid`. The demo stack is expected to fail this check;
the test stack passes it because `docker-compose.test.yml` declares a fixed
identifier.

### The key document assertion says the response is HTML

**Symptom.**

```text
hub-keys assertion failed: response is HTML, not a Hub key document
```

**Cause.** Something in front of the API, usually a proxy or the frontend, is
answering `/.well-known/hub-keys` with a page rather than passing it through. A
naive `curl` would look like it worked.

**Next step.** Fix the routing so the path reaches the API. This is worth
treating as urgent: consumers verifying receipts against that URL would be
reading a 404 page.

### A receipt fails to verify

**Symptom.** `examples/verify_custody.py` exits non-zero with a bare
`cryptography.exceptions.InvalidSignature` traceback.

**Cause.** The signature does not match the checksum under the published key.
Either the receipt was altered, the content changed, or the receipt was
produced under a key the Hub no longer publishes. On the demo stack the
generated `hub-dev-` key lives in the API container's filesystem
(`.aihub/hub_signing_ed25519.pem`), so recreating the container generates a
new key and earlier receipts stop verifying; see
[QUICKSTART.md](QUICKSTART.md#8-about-the-demo-stacks-key-identifier).

**Next step.** Confirm the receipt's `signing_key_id` appears in
`/.well-known/hub-keys`, and confirm the checksum matches the content you hold.
The bare traceback is a known rough edge, recorded in
[MEASURED-REPORT.md](MEASURED-REPORT.md); the exit code is correct and
safe to gate on.

### A receipt has no signature at all

**Symptom.** `signature_b64` is null on a version whose content you uploaded
directly.

**Cause.** In this release, automatic signing happens on the URI-ingest custody
path, where the worker signs after pulling and hashing the bytes. A direct
multipart upload records a checksum without signing it.

**Next step.** Sign explicitly, as the release evidence does, with
`scripts/sign_custody_receipt_in_stack.py`, or attach an externally produced
signature through the supply-chain route.
[QUICKSTART.md](QUICKSTART.md) shows the sequence.

## Tests and gates

### The functional assertion cannot find a workbook

**Symptom.** The assertion exits complaining about a missing catalogue file.

**Cause.** The workbook is generated, not committed. `.gitignore` excludes it
deliberately, so that a committed copy can never be confused with a hand-edited
one.

**Next step.** Generate it first, then run the harness and the assertion
against the same run.

```sh
python scripts/generate_functional_test_cases_xlsx.py
python scripts/validate_catalogue_contracts.py --from-app
```

### The unit count gate fails to collect

**Symptom.** `pytest collection exited 2` from
`scripts/assert_pytest_unit_count.py`, with no test-level error.

**Cause.** Usually the interpreter, not the tests. The script shells out to
`pytest`, and an ambient Python without the backend requirements installed will
fail collection at import time.

**Next step.** Install the backend requirements into the interpreter you are
actually using, then re-run from the repository root.

```sh
cd backend && pip install -r requirements.txt && cd ..
python scripts/assert_pytest_unit_count.py
```

### The coverage gate refuses

**Symptom.**

```text
Tier B (unset) → strictest: combined line 78.90% < floor 79% (branch was 60.12%, floor 59%)
```

**Cause.** Either coverage genuinely regressed, or `EDITION` was not set for
the run. An unset or unrecognised edition takes the strictest floor on each
metric rather than a lenient default, which is why the label reads `(unset)`.

**Next step.** Set `EDITION=community` and re-run
`./scripts/run_combined_coverage.sh gate`. If the refusal persists, the
coverage moved and the answer is a test, not a lower floor. Floors in this
repository only ever go up, and only after a fresh measurement.

### Playwright times out during teardown

**Symptom.** The browser suite finishes but the process hangs, or teardown
reports a timeout.

**Cause.** Parallel workers competing for one stack, or a teardown that never
completes.

**Next step.** Keep `PLAYWRIGHT_WORKERS=1`, read `frontend/playwright-report/`,
and confirm `frontend/e2e/global.teardown.ts` and the teardown watchdog reporter are still
wired into `frontend/playwright.config.ts`. Playwright is pinned to 1.59.1 for this
reason; see [CONTRIBUTING.md](../CONTRIBUTING.md).

## Still stuck

Open an issue with the failing command, the first unhealthy container from
`docker compose ps`, and the last 50 lines of that container's log. Please do
not paste secrets, and do not report a suspected vulnerability in a public
issue; [SECURITY.md](../SECURITY.md) has the private route.
