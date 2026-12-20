# Register an agent application and what it depends on

An agent is a model, a prompt, some tools and the code that joins them. When one
of those changes, you need to know which agents it touches. In this tutorial you
register an application with its prompt and tool, link them, and then ask that
question.

Allow about ten minutes.

**Tested.** Every command and reply on this page was run against a Community Hub on
20 December 2026. Identifiers differ on every run, and long replies are
shortened.

![An application linked to the model, prompt and tool it uses](../img/lineage.svg)

## Contents

- [Before you start](#before-you-start)
- [1. Register the application](#1-register-the-application)
- [2. Register a tool with its schema](#2-register-a-tool-with-its-schema)
- [3. Register the prompt](#3-register-the-prompt)
- [4. Link them](#4-link-them)
- [5. Ask what a change would touch](#5-ask-what-a-change-would-touch)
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

## 1. Register the application

```sh
APP_ID=$(api POST /applications '{
  "name": "email-writer",
  "description": "Agent that drafts customer emails",
  "owner": "growth",
  "tags": ["tutorial", "agent"]
}' | field '["id"]')

api GET "/applications/$APP_ID/versions" | python3 -c '
import sys, json
for v in json.load(sys.stdin)["items"]:
    print(v["version"], v["lifecycle_status"])'
```

```text
1.0 draft
```

You did not create that version. Applications get a `1.0` automatically. Add your
own when you have something to release, and say where it runs:

```sh
api POST "/applications/$APP_ID/versions" '{
  "version": "1.1.0",
  "deployment_environment": "staging",
  "changelog": "Uses the CRM lookup tool"
}' | field '["deployment_environment"]'
```

```text
staging
```

`deployment_environment` is a label you choose. The Hub does not deploy anything.

## 2. Register a tool with its schema

Tools have no special field for a function definition, so keep it in the version's
`metadata`. Any JSON object is accepted:

```sh
TOOL_ID=$(api POST /tools '{
  "name": "crm-lookup",
  "description": "Finds a customer by email address",
  "owner": "growth",
  "tags": ["tutorial"]
}' | field '["id"]')

api POST "/tools/$TOOL_ID/versions" '{
  "version": "1.0.0",
  "deployment_environment": "staging",
  "metadata": {
    "function": {
      "name": "crm_lookup",
      "parameters": {
        "type": "object",
        "properties": {"email": {"type": "string"}},
        "required": ["email"]
      }
    }
  }
}' | field '["version"]'
```

```text
1.0.0
```

Keep credentials out of metadata. Everyone who can sign in can read it.

## 3. Register the prompt

```sh
AGENT_PROMPT_ID=$(api POST /prompts '{
  "name": "email-writer-system-prompt",
  "owner": "growth",
  "tags": ["tutorial"]
}' | field '["id"]')

api POST "/prompts/$AGENT_PROMPT_ID/versions" '{
  "version": "1.0.0",
  "template": "You write short, friendly emails for {{company}}.",
  "variables": ["company"]
}' | field '["content_kind"]'
```

```text
inline
```

New to prompts? See [Register and version a prompt template](prompt-templates.md).

## 4. Link them

A lineage edge points from one asset to another and names the relation. The name
is yours, up to 64 characters. Pick a small set and stick to it:

```sh
link() {  # link FROM_TYPE FROM_ID TO_TYPE TO_ID RELATION
  api POST /lineage/edges "{
    \"from_asset_type\": \"$1\", \"from_asset_id\": \"$2\",
    \"to_asset_type\": \"$3\", \"to_asset_id\": \"$4\", \"relation\": \"$5\"
  }" | field '["relation"]'
}

link prompt "$AGENT_PROMPT_ID" application "$APP_ID" used_by
link tool "$TOOL_ID" application "$APP_ID" used_by
```

```text
used_by
used_by
```

Edges join assets, not versions. If the exact version matters, record it in the
application version's `metadata`.

## 5. Ask what a change would touch

What does this agent depend on?

```sh
api GET "/lineage/neighbors?asset_type=application&asset_id=$APP_ID" | python3 -c '
import sys, json
for e in json.load(sys.stdin)["parents"]:
    print(e["from_asset_type"], e["relation"])' | sort
```

```text
prompt used_by
tool used_by
```

And the other way round: if I change this tool, what uses it?

```sh
api GET "/lineage/neighbors?asset_type=tool&asset_id=$TOOL_ID" | python3 -c '
import sys, json
for e in json.load(sys.stdin)["children"]:
    print(e["to_asset_type"], e["to_asset_id"])'
```

One line comes back: the `email-writer` application. Community answers one hop at
a time. To go further, ask again for each result. The whole graph in one query is
Commercial.

## What you did

You registered an agent together with what it depends on, and answered "what
breaks if I change this?" from the record and not from memory. Next:

- Link the model it calls, as in
  [A model's life through the Hub](model-lifecycle.md#4-record-lineage).
- [Lineage in the user guide](../USER-GUIDE.md#lineage).
- [Audit events](../reference/audit-events.md): every edge leaves a record.
