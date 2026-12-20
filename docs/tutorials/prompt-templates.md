# Register and version a prompt template

A prompt is as much a part of an AI system as the model, and it changes more
often. In this tutorial you give one an identity and a version, render it with
real values, and publish it so nobody can quietly edit it afterwards.

Allow about five minutes.

**Tested.** Every command and reply on this page was run against a Community Hub on
20 December 2026. Identifiers differ on every run, and long replies are
shortened.

## Contents

- [Before you start](#before-you-start)
- [1. Create the prompt](#1-create-the-prompt)
- [2. Add a version](#2-add-a-version)
- [3. Preview it](#3-preview-it)
- [4. Publish it](#4-publish-it)
- [5. Change it the right way](#5-change-it-the-right-way)
- [What you did](#what-you-did)

## Before you start

Finish at least section 1 of [Getting started](../QUICKSTART.md), so that a
development Hub answers on `http://localhost:9001`. You need `curl` and Python 3
on the host. Run every block in the same `bash` or `zsh` terminal, in order.

Sign in once and define two small helpers. `api` calls the Hub and `field` picks
one value out of the reply:

```sh
export HUB=http://localhost:9001
TOKEN=$(curl -s -X POST "$HUB/api/v1/auth/login" \
  -d 'username=admin@localhost' -d 'password=admin-change-me' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

api() {  # api METHOD PATH [JSON]
  curl -s -X "$1" "$HUB/api/v1$2" -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' ${3:+-d "$3"}
}
field() { python3 -c "import sys,json; print(json.load(sys.stdin)$1)"; }
```

Asset names are unique. If you run this page twice, change the names, or the create
calls answer `asset.name_taken`.

## 1. Create the prompt

```sh
PROMPT_ID=$(api POST /prompts '{
  "name": "welcome-email",
  "description": "First email a new customer receives",
  "owner": "growth",
  "tags": ["tutorial", "email"]
}' | field '["id"]')
echo "$PROMPT_ID"
```

This is only the identity. The text lives on a version.

## 2. Add a version

Put variables in double braces and list their names:

```sh
PROMPT_V1=$(api POST "/prompts/$PROMPT_ID/versions" '{
  "version": "1.0.0",
  "template": "Hello {{name}}, welcome to {{team}}.",
  "variables": ["name", "team"]
}' | field '["id"]')
```

A prompt version has `content_kind: "inline"`: the text is stored in the database
itself. Prompts have no upload routes, because the template is the content.

## 3. Preview it

```sh
api POST "/prompts/$PROMPT_ID/preview" \
  '{"version": "1.0.0", "variables": {"name": "Asha", "team": "Platform"}}'
```

```json
{"rendered":"Hello Asha, welcome to Platform.","version_used":"1.0.0"}
```

Preview fills in the template. It does not call a model. Leave out `version` and
you get the newest one.

Now forget a variable:

```sh
api POST "/prompts/$PROMPT_ID/preview" '{"variables": {"name": "Asha"}}'
```

```json
{"rendered":"Hello Asha, welcome to {{team}}.","version_used":"1.0.0"}
```

A missing value is left in place and is not an error. If your application renders
templates through this route, check the result for a leftover `{{`.

## 4. Publish it

```sh
api POST "/prompts/$PROMPT_ID/versions/$PROMPT_V1/lifecycle" \
  '{"status": "published"}' | field '["lifecycle_status"]'
```

```text
published
```

The text is now fixed. Try to change it:

```sh
api PATCH "/prompts/$PROMPT_ID/versions/$PROMPT_V1" '{"template": "Hi {{name}}!"}'
```

```json
{"detail":{"detail":"Field 'template' cannot be changed after the version is published",
 "code":"version.immutable_after_publish","field":"template"}}
```

## 5. Change it the right way

Add a version, publish it, and deprecate the old one:

```sh
PROMPT_V2=$(api POST "/prompts/$PROMPT_ID/versions" '{
  "version": "1.1.0",
  "template": "Hi {{name}}, {{team}} is glad you are here.",
  "variables": ["name", "team"],
  "changelog": "Warmer opening"
}' | field '["id"]')

api POST "/prompts/$PROMPT_ID/versions/$PROMPT_V2/lifecycle" '{"status": "published"}' >/dev/null
api POST "/prompts/$PROMPT_ID/versions/$PROMPT_V1/lifecycle" '{"status": "deprecated"}' >/dev/null

api GET "/prompts/$PROMPT_ID/versions" | python3 -c '
import sys, json
for v in json.load(sys.stdin)["items"]:
    print(v["version"], v["lifecycle_status"])'
```

```text
1.1.0 published
1.0.0 deprecated
```

![The four lifecycle states and the moves allowed between them](../img/lifecycle.svg)

Both versions stay readable, so you can still show exactly what a customer was
sent last month.

## What you did

You gave a prompt an identity, rendered it, froze it and replaced it without
losing the old text. Next:

- [Register an agent application](agent-application.md) that uses this prompt.
- [Prompts in the API tour](../reference/api-tour.md).
- [Versions and lifecycle](../USER-GUIDE.md#versions-and-lifecycle) in depth.
