# Configure authentication and API keys

**Goal:** set up sign-in for people and API keys for scripts, and tune the
settings that govern them.

**Prerequisites:** a running Hub and the bootstrap administrator's password.
Commands use `HUB=http://localhost:9001`; replace it with your API URL.

## Contents

- [How Community authenticates](#how-community-authenticates)
- [1. Set the bootstrap administrator](#1-set-the-bootstrap-administrator)
- [2. Set the token signing secret](#2-set-the-token-signing-secret)
- [3. Sign in and get a token](#3-sign-in-and-get-a-token)
- [4. Mint, list and revoke API keys](#4-mint-list-and-revoke-api-keys)
- [5. Use a key](#5-use-a-key)
- [6. Enable password reset email](#6-enable-password-reset-email)
- [7. Tune rate limits](#7-tune-rate-limits)
- [Check that it worked](#check-that-it-worked)
- [If it did not work](#if-it-did-not-work)

## How Community authenticates

Community has local accounts only. There are two credentials:

| credential | for | how it is sent | how it ends |
|---|---|---|---|
| bearer token (JWT, HS256, signed with `SECRET_KEY`) | people and the web interface | `Authorization: Bearer <token>`, or the `auth_token` cookie the login sets | expires after `ACCESS_TOKEN_EXPIRE_MINUTES` (60); `POST /api/v1/auth/logout` revokes it at once; a password change or reset revokes every token the account was issued before it |
| API key (`ahub_` followed by a random string) | scripts, CI, the SDK | `X-API-Key: <key>` | `DELETE /api/v1/auth/api-keys/{key_id}`, effective on the next request |

OIDC, SAML, SCIM and LDAP are Commercial; their routes answer HTTP 403 here.
The code is in `backend/app/core/security.py` and `backend/app/api/auth_api.py`.

## 1. Set the bootstrap administrator

Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` before the first boot. On every start
the API creates that account, with role `admin`, if no user with that email
exists. It never changes an existing account's password unless you also set
`ADMIN_PASSWORD_RESET=true`, which resets it from `ADMIN_PASSWORD` on that boot
and logs a warning. Remove the flag again after one restart.

Outside development, the API refuses to start while `ADMIN_PASSWORD` is the
shipped `admin-change-me` or begins with `CHANGE_ME`.

## 2. Set the token signing secret

Set `SECRET_KEY` to a long random value, for example the output of
`openssl rand -hex 32`. Every bearer token is signed with it. Changing it
invalidates every token already issued, so everyone signs in again; API keys
are not affected.

## 3. Sign in and get a token

Login takes form fields, not JSON:

```sh
TOKEN=$(curl -s -X POST "$HUB/api/v1/auth/login" \
  -d 'username=admin@localhost' -d 'password=admin-change-me' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
curl -s "$HUB/api/v1/auth/me" -H "Authorization: Bearer $TOKEN"
```

`/auth/me` returns your `id`, `email`, `role`, `full_name` and `is_active`.

Bearer tokens depend on Redis. Each request checks the token's identifier
against a revocation list in Redis, and if Redis cannot answer, the API refuses
with HTTP 503 `Authentication revocation check unavailable` rather than
admitting a token that may have been revoked. API keys do not use that list.

## 4. Mint, list and revoke API keys

In Community only an `admin` can manage API keys, and a key acts with the
role of the admin who minted it. Give each key a name you will recognise:

```sh
curl -s -X POST "$HUB/api/v1/auth/api-keys" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name": "ci-publisher"}'
```

```json
{"id": "…", "name": "ci-publisher", "key": "ahub_…", "key_prefix": "ahub_…"}
```

The `key` value is shown once. Only its SHA-256 hash is stored. List your keys
(names and a non-secret prefix only) and revoke one:

```sh
curl -s "$HUB/api/v1/auth/api-keys" -H "Authorization: Bearer $TOKEN"
curl -s -X DELETE "$HUB/api/v1/auth/api-keys/$KEY_ID" -H "Authorization: Bearer $TOKEN"
```

Revocation sets `revoked_at`; the next request with that key gets HTTP 401.
Revoking twice is harmless.

Because every key carries admin rights, store keys as secrets, give each
pipeline its own, and revoke a key as soon as it is not needed. Per-role keys
are not available in Community.

## 5. Use a key

```sh
curl -s "$HUB/api/v1/models?limit=5" -H "X-API-Key: $AHUB_API_KEY"
```

With the SDK or CLI, set `AHUB_API_KEY` and `AHUB_BASE_URL`; see
[Use the Python SDK and CLI](use-the-python-sdk.md).

## 6. Enable password reset email

Without SMTP, `POST /api/v1/auth/forgot-password` still returns
`{"status":"ok"}` (it always does, so it cannot be used to discover accounts)
but sends nothing. To send mail, set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`,
`SMTP_PASSWORD`, `EMAIL_FROM` and either `SMTP_STARTTLS` or `SMTP_USE_SSL`.

The link in the email is `FRONTEND_BASE_URL` followed by
`/login/reset-password?token=…`, so `FRONTEND_BASE_URL` must be the address a
browser uses. The token lasts `PASSWORD_RESET_TOKEN_TTL_MINUTES` (60). For
local development only, `PASSWORD_RESET_RETURN_LINK_DEBUG=true` returns the
link in the response instead.

`GET /api/v1/edition` reports `"smtp_configured"`, so you can confirm the
setting took effect without sending mail.

### What a password change or reset does to sessions

A password change (`POST /api/v1/auth/change-password`) or a completed reset
(`POST /api/v1/auth/reset-password`) records a per-user cutoff in the Redis
revocation store. Every access token issued to that account before the cutoff
is then refused, compared through the token's millisecond `iat_ms` claim.

- **Change** returns `{"status": "ok", "access_token": …, "token_type": "bearer"}`
  with a fresh token, and re-sets the `auth_token` cookie when the request used
  it, so only the session that made the change continues.
- **Reset** ends every session; the user signs in again with the new password.
- **If Redis cannot record the cutoff,** the request fails with HTTP 503
  `Token revocation is unavailable; the password was not changed`, and the
  password stays as it was.
- **Not affected:** API keys, and the boot-time `ADMIN_PASSWORD_RESET`, which
  replaces the admin password without revoking tokens.

## 7. Tune rate limits

| variable | default | applies to |
|---|---|---|
| `RATE_LIMIT_LOGIN_PER_ACCOUNT` | 5 per minute | failed logins for one account |
| `RATE_LIMIT_LOGIN_PER_IP` | 20 per minute | failed logins from one client address |
| `RATE_LIMIT_FORGOT_PER_ACCOUNT` / `_PER_IP` | 3 / 10 per hour | forgot-password requests |
| `RATE_LIMIT_RESET_PER_IP` | 5 per hour | reset submissions |
| `RATE_LIMIT_CHANGE_PASSWORD_PER_USER` | 10 per hour | change-password requests |
| `RATE_LIMIT_AUTHENTICATED_PER_PRINCIPAL` | 600 per minute | every request that carries a bearer token |

A refusal is HTTP 429 with a `Retry-After` header. Counters live in Redis and
fall back to process memory if Redis is unreachable. A login lockout writes a
`rate_limit_lockout` audit event. The client address is the TCP peer unless
that peer is listed in `TRUSTED_PROXIES`; only then is `X-Forwarded-For` read,
from the right. Behind a proxy, set `TRUSTED_PROXIES` and have the proxy
overwrite the header; see
[Put the Hub behind TLS and a reverse proxy](put-behind-a-reverse-proxy.md#3-pass-the-client-address).

## Check that it worked

- `curl -s "$HUB/api/v1/auth/me" -H "X-API-Key: $AHUB_API_KEY"` returns the
  admin who minted the key.
- After revocation, the same call returns HTTP 401 `Not authenticated`.
- `curl -s -X POST "$HUB/api/v1/auth/logout" -H "Authorization: Bearer $TOKEN"`
  returns `{"status":"ok"}`, and the next request with that token returns 401.

## If it did not work

| what you see | likely cause |
|---|---|
| 401 `Incorrect email or password` | wrong credentials, or the account is inactive |
| 401 `Not authenticated` with a key | the key was revoked, mistyped, or does not start with `API_KEY_PREFIX` |
| 403 `Insufficient permissions` | your role does not allow the operation; see [Roles and permissions](../reference/roles-and-permissions.md) |
| 503 `Authentication revocation check unavailable` | Redis is down or `REDIS_URL` is wrong |
| 429 with `Retry-After` | a rate limit; wait, or raise the limit |

More in [Troubleshooting](../TROUBLESHOOTING.md#authentication).
