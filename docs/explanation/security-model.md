# Security model

What the Hub protects, the controls it implements, what it leaves to the
operator, and the known limits of those controls. To report a vulnerability,
follow [SECURITY.md](../../SECURITY.md), never a public issue.

## Contents

- [What is being protected](#what-is-being-protected)
- [Trust boundaries](#trust-boundaries)
- [Controls in the code](#controls-in-the-code)
- [What the operator must provide](#what-the-operator-must-provide)
- [Known limits](#known-limits)

## What is being protected

| asset | threat | main control |
|---|---|---|
| the catalogue record | unauthorised or untraceable change | authentication, roles, the audit log |
| stored content | silent change in storage | SHA-256 recorded at ingest, re-checked by `…/content/verify` |
| custody receipts | forgery, or a signature over content the Hub did not hash | Ed25519 key held only by the API; public verification from `/.well-known/hub-keys` |
| credentials | theft, reuse after revocation, guessing | hashing, revocation, rate limits |
| the API host | being used to reach internal services | the outbound URL guard |

## Trust boundaries

```mermaid
flowchart LR
    subgraph untrusted["Untrusted"]
        user["Browsers, SDK and CLI clients"]
        verifier["Receipt verifiers"]
        sources["Source URIs for custody ingest"]
    end
    subgraph operator["Operator-controlled"]
        proxy["TLS proxy or ingress"]
        api["API"]
        fe["Frontend"]
        stores[("Postgres, object storage, Redis")]
    end
    user --> proxy --> fe
    proxy --> api
    verifier --> proxy
    api --> stores
    api -->|"URL guard"| sources
```

The API is the only component that decides anything. The frontend forwards to
it and holds no rules of its own. The data stores trust the API's credentials;
the Hub trusts the stores to return the object a key names.

## Controls in the code

**Refusing insecure configuration.** `backend/app/core/startup_checks.py`
refuses to start, naming every offender at once, when `SECRET_KEY`,
`ADMIN_PASSWORD`, `MINIO_ACCESS_KEY` or `MINIO_SECRET_KEY` hold their shipped
values, when a secret or the Postgres password begins `CHANGE_ME`, when
`CORS_ORIGINS` contains `*`, or when demo mode is misconfigured. Only `DEBUG`,
`TESTING` or `ALLOW_INSECURE_DEFAULTS` turn the refusal into a warning; the
production Compose file leaves `ALLOW_INSECURE_DEFAULTS=false`.

**Authentication** (`backend/app/core/auth.py`, `backend/app/core/security.py`):

- Passwords are hashed with bcrypt (`BCRYPT_ROUNDS`, default 12).
- Access tokens are HS256 JWTs signed with `SECRET_KEY`, with a unique `jti`
  a millisecond issue time `iat_ms`, and an expiry
  (`ACCESS_TOKEN_EXPIRE_MINUTES`, default 60). Logout puts the `jti` on a Redis
  revocation list until the token would have expired. A password change or
  reset writes a per-user cutoff that rejects every token issued to the account
  before it; the change hands the acting session a fresh token, and if Redis
  cannot record the cutoff the password is not changed (HTTP 503). If Redis
  cannot be consulted, a bearer request is refused with HTTP 503 rather than
  admitted. A token without a `jti` is rejected.
- The login cookie `auth_token` is `HttpOnly`, `SameSite=Lax`, and `Secure`
  unless `DEBUG=true`.
- API keys are stored only as SHA-256 hashes, must carry the `API_KEY_PREFIX`,
  and stop working on the request after revocation.
- Forgot-password always answers the same way, so it cannot reveal which
  accounts exist; reset tokens are random, stored hashed, and expire.

**Authorisation.** Three roles, enforced per route by `require_roles`; see
[Roles and permissions](../reference/roles-and-permissions.md). Purge, user
management, API keys, the audit log and module approval are admin-only.

**Rate limits** (`backend/app/core/rate_limit.py`). Failed logins per account
and per client address, password-reset requests, and 600 requests per minute
per bearer credential, by default. A login lockout is audited.

**Outbound requests** (`backend/app/core/url_guard.py`). Before the Hub fetches
a URI for custody, or posts a webhook, it resolves the host and refuses
private, loopback, link-local, reserved and cloud-metadata addresses, so a
public name that resolves to an internal address is caught too.
`URL_GUARD_ALLOW_PRIVATE=true` is an explicit operator opt-out.

**Custody signing** (`backend/app/core/signing.py`). The private key stays in
the API process; a generated key file is written with mode `0600`. The public
document is unauthenticated by design. A generated key is marked `"dev": true`
and published as `hub-dev-…` so verifiers can refuse it.

**Audit.** Catalogue, lineage and account changes write their audit event in
the same transaction as the change; Community offers no route to edit or
delete events.

**Containment.** The API image runs as an unprivileged user (uid 10001) and the
frontend image as a non-root user. Unhandled errors return a generic HTTP 500;
the detail goes only to the log. `/metrics` is off by default and, when on,
requires `METRICS_TOKEN`. Demo credentials are never published when the
deployment's public URLs are not loopback addresses.

**Edition boundary.** Commercial operations answer 403 unless an installed,
validly licensed plugin claims them. Reaching Commercial behaviour without that
is a security bug under [SECURITY.md](../../SECURITY.md).

## What the operator must provide

The Compose files publish plain HTTP. The following are yours:

- TLS termination, a proxy that overwrites `X-Forwarded-For`, and
  `TRUSTED_PROXIES` naming that proxy ([guide](../how-to/put-behind-a-reverse-proxy.md#3-pass-the-client-address));
- secret storage for `SECRET_KEY`, the database and object-store credentials,
  and the signing key, and a backup of the signing key;
- network policy, so that Postgres, the object store and Redis are not reachable from
  outside;
- backups of Postgres and object storage ([guide](../BACKUP-AND-UPGRADE.md));
- Redis availability, since bearer-token requests fail without it.

## Known limits

These are properties of the current code, stated so you can plan around them.

- **No tenant isolation.** Community is single-tenant. Every signed-in user
  sees the whole catalogue their role allows.
- **API keys carry admin rights.** Only admins can mint keys, and a key acts as
  its owner. There are no scoped or read-only keys.
- **Client addresses depend on `TRUSTED_PROXIES`.** By default
  `X-Forwarded-For` is ignored, so behind a proxy every client shares the
  proxy's address in the per-address limits until you list the proxy. A
  trusted proxy that passes a client-written header through unchanged can
  still let that client choose its address, so have the proxy overwrite it.
  The per-account limit applies either way.
- **Revocation lives in Redis.** The Compose files give Redis no volume. If
  Redis loses its data, tokens revoked by logout or by a password change are
  accepted again until they expire (at most `ACCESS_TOKEN_EXPIRE_MINUTES`).
- **API keys survive a password change.** Revoke them separately; the
  boot-time `ADMIN_PASSWORD_RESET` revokes no tokens either.
- **Rate-limit counters fall back to process memory** if Redis is unreachable,
  so they are then per process, not shared.
- **One published signing key.** Rotation makes earlier receipts unverifiable
  from the key document. Receipts carry no timestamp or asset context.
- **Presigned URLs are bearer credentials** for one object until they expire
  (`CONTENT_PRESIGN_*_TTL_SECONDS`, default 900 seconds).
- **Declared metadata is not verified.** Licences, tags, model cards and
  external URIs are recorded as given.
- **The object store is trusted.** Verification detects bytes that no longer
  match a recorded checksum, but it cannot make a hostile storage administrator
  honest.

[SECURITY.md](../../SECURITY.md) lists what is in and out of scope for
reports, including the deliberate development defaults.
