# Manage users and roles

**Goal:** give colleagues their own accounts with the right role, and know
what Community can and cannot do about users.

**Prerequisites:** a running Hub and an `admin` bearer token in `$TOKEN` (see
[Configure authentication](configure-authentication.md#3-sign-in-and-get-a-token)).
`HUB` is your API URL.

## The three roles

| role | can |
|---|---|
| `viewer` | read: list, get, search, discovery, lineage, download and verify content |
| `editor` | everything a viewer can, plus create and change assets, versions, content, lifecycle and lineage edges, and archive and restore assets |
| `admin` | everything an editor can, plus purge, approve or reject modules, read the audit log, manage users and API keys, pin featured assets and run the demo seed |

The exact per-operation list is in
[Roles and permissions](../reference/roles-and-permissions.md).

## Create a user

```sh
curl -s -X POST "$HUB/api/v1/auth/register" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"email": "dana@example.com", "password": "choose-a-long-password", "full_name": "Dana", "role": "editor"}'
```

The response is HTTP 201 with the new user's `id`, `email`, `role`,
`full_name` and `is_active`. `role` defaults to `viewer` when you leave it out.
The email must be a valid address and not already registered, or you get HTTP
400 `Email already registered`. The call writes a `user_register` audit event.

Send the person their password over a channel you trust. They can then change
it themselves:

```sh
curl -s -X POST "$HUB/api/v1/auth/change-password" \
  -H "Authorization: Bearer $THEIR_TOKEN" -H 'Content-Type: application/json' \
  -d '{"current_password": "choose-a-long-password", "new_password": "their-own-password"}'
```

The new password must be at least 8 characters. The response carries a fresh
`access_token`; every token issued to the account before the change stops
working, and API keys are not affected. If SMTP is configured, they can also
use "Forgot password" on the sign-in page; completing a reset ends all of the
account's sessions.

## List users

```sh
curl -s "$HUB/api/v1/auth/users" -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

## What Community does not do

- **Change a role, deactivate or delete a user.** There is no Community route
  for it. `PATCH /api/v1/enterprise/users/{user_id}` exists in the schema but
  is a Commercial operation and answers HTTP 403. Choose the role carefully at
  creation.
- **A user-management page.** The web interface in this repository does not
  call the register or list routes; use the API.
- **Groups, SCIM provisioning or single sign-on.** These are Commercial.
- **Scoped API keys.** Only an admin can mint a key, and the key has that
  admin's rights.

If you must stop an account from signing in, the only lever Community has is
outside the API: the `users` table has an `is_active` column, and every login
and every authenticated request requires it to be true. Changing it directly in
Postgres is a database operation the Hub does not audit; take a backup first
and record what you did.

The demo account is a special case: when `DEMO_MODE` is false, every start of
the API deactivates the account at `DEMO_EMAIL`.

## Check that it worked

Sign in as the new user and read your own profile:

```sh
curl -s -X POST "$HUB/api/v1/auth/login" -d 'username=dana@example.com' -d 'password=choose-a-long-password'
```

Then call `GET /api/v1/auth/me` with the returned token: `role` is the one you
chose. A viewer who tries to create an asset gets HTTP 403
`Insufficient permissions`.

## If it did not work

- HTTP 422 on register: the body failed validation, usually an invalid email
  address or an unknown `role`. Roles are exactly `viewer`, `editor`, `admin`.
- HTTP 403 `Insufficient permissions`: the token you used is not an admin's.
- HTTP 400 `Invalid organization_id`: you passed `organization_id`.
  Organisations are Commercial; leave it out.
