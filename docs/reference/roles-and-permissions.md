# Roles and permissions

Community has three roles, stored on each user (`users.role`) and defined in
`backend/app/models/user.py`. A route either is public, needs any signed-in
user, or names the roles it allows through `require_roles(...)` in
`backend/app/core/security.py`. This page lists what each Community route
requires, read from the route definitions.

A missing or invalid credential is HTTP 401 `Not authenticated`. A valid
credential with the wrong role is HTTP 403 `Insufficient permissions`. A
Commercial operation answers HTTP 403 with the edition message for every role.

| role | in one line |
|---|---|
| `viewer` | reads everything Community exposes to signed-in users |
| `editor` | viewer, plus creating and changing catalogue content |
| `admin` | editor, plus destructive, governance and account operations |

An API key acts with the role of the user who minted it. Only admins can mint
keys, so every API key in Community has admin rights.

## Public (no credentials)

`GET /api/health`, `GET /api/health/ready`, `GET /api/v1/edition`,
`GET /.well-known/hub-keys`, `GET /openapi.json`, `/api/docs`, `/api/redoc`,
`POST /api/v1/auth/login`, `POST /api/v1/auth/forgot-password`,
`POST /api/v1/auth/reset-password`, and `POST /api/v1/auth/logout` (which also
works without a token). `GET /metrics`, when enabled, needs `METRICS_TOKEN`
rather than a user.

## Catalogue: the seven families

`{family}` is `models`, `datasets`, `prompts`, `applications`, `tools`,
`artifacts` or `modules`.

| operation | viewer | editor | admin |
|---|---|---|---|
| list, get, list versions, get a version | yes | yes | yes |
| `POST …/content/verify`, `GET …/content/download`, `GET …/content/download-url` | yes | yes | yes |
| create an asset, `PATCH` an asset | no | yes | yes |
| archive (`DELETE /{family}/{id}`) and restore | no | yes | yes |
| purge (`DELETE /{family}/{id}/purge`) | no | no | yes |
| create, `PATCH` or delete a version; lifecycle transitions | no | yes | yes |
| every content attach route (upload, presign-upload, commit, external-uri, endpoint, inline, artifact-ref) and detach | no | yes | yes |
| `POST /prompts/{id}/preview` | yes | yes | yes |
| `POST /artifacts/{id}/upload` (legacy) | no | yes | yes |
| `GET /artifacts/{id}/download-url` (legacy) | yes | yes | yes |

Inside the routes, two more rules apply: only a platform administrator (an
admin with no organisation) can set a model's `is_public`; for anyone else the
field is silently dropped. Module content downloads need an approved version
for every role.

## Modules

| operation | viewer | editor | admin |
|---|---|---|---|
| `GET /modules/{id}/versions`, `GET …/download-url`, `POST …/verify-signature` | yes | yes | yes |
| `POST /modules/{id}/versions` (publish for approval), `POST …/upload`, `PATCH …/supply-chain` | no | yes | yes |
| `POST …/approve`, `POST …/reject` | no | no | yes |
| `GET /modules/approvals/pending`, `GET /modules/audit/events` | no | no | yes |

## Lineage, audit, search and discovery

| operation | viewer | editor | admin |
|---|---|---|---|
| `GET /lineage/neighbors` | yes | yes | yes |
| `POST /lineage/edges`, `DELETE /lineage/edges/{id}` | no | yes | yes |
| `GET /audit/events` | no | no | yes |
| `GET /search`, saved searches (your own) | yes | yes | yes |
| discovery lists, recommendations, assist | yes | yes | yes |
| `POST /discovery/featured`, `DELETE /discovery/featured/{pin_id}` | no | no | yes |
| `GET /analytics/org-dashboard`, `GET /dashboard/stats` | yes | yes | yes |
| `GET /analytics/events`, `GET /analytics/top-assets` | no | no | yes |
| `POST /embed/backfill` | no | no | yes |

## Accounts and administration

| operation | viewer | editor | admin |
|---|---|---|---|
| `GET /auth/me`, `POST /auth/change-password` | yes | yes | yes |
| `POST /auth/register`, `GET /auth/users` | no | no | yes |
| `GET`, `POST /auth/api-keys`, `DELETE /auth/api-keys/{key_id}` (your own keys) | no | no | yes |
| `GET /admin/archived` | no | no | yes |
| `POST /demo/seed` | no | no | yes |

All paths above are under `/api/v1`.

## What Community does not have

There is no role-change, deactivation or deletion route for users, no custom
roles, no per-key scopes, and no organisation or project membership: those
operations are Commercial or absent. See
[Manage users and roles](../how-to/manage-users-and-roles.md#what-community-does-not-do).
