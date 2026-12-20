# Getting started

This tutorial takes you from a clone to a working Hub that already holds an
evaluation catalogue, then to a model of your own, uploaded content, a verified
checksum and a custody receipt you verify from published keys. Allow around
fifteen minutes, most of it waiting for images to build. Terms in bold are
defined in the [glossary](GLOSSARY.md).

**Warning.** The development stack you start here generates its signing key
inside the API container. Recreating that container creates a new key, and
receipts signed under the old one stop verifying. That is fine for this
tutorial. Section 8 explains why, and
[Sign and verify custody receipts](how-to/sign-and-verify-custody-receipts.md)
shows how to configure a key that lasts.

You need Docker with Compose v2, roughly 6 GB of free memory, and Python 3.12
on the host for the two verification scripts. Ports 9000, 9001, 9010
and 9432 must be free.

## Contents

- [1. Clone and start](#1-clone-and-start)
- [2. What the seed put there](#2-what-the-seed-put-there)
- [3. Get a token](#3-get-a-token)
- [4. Register an asset](#4-register-an-asset)
- [5. Attach content](#5-attach-content)
- [6. Verify the content](#6-verify-the-content)
- [7. Verify a custody receipt from published keys](#7-verify-a-custody-receipt-from-published-keys)
- [8. About the demo stack's key identifier](#8-about-the-demo-stacks-key-identifier)
- [Where to go next](#where-to-go-next)

## 1. Clone and start

```sh
git clone https://github.com/agentanywhere/ai-asset-hub.git
cd ai-asset-hub
make demo
```

`make demo` is `SEED_DEMO=true EDITION=community docker compose up -d --build`.
A plain `docker compose up` after `cp .env.example .env` also seeds, because
`.env.example` sets `SEED_DEMO=true` and development compose interpolates
`${SEED_DEMO:-true}`. The first run builds both images, which takes a while;
later runs start in seconds. Set `SEED_DEMO=false` in `.env` if you want the
next boot to skip planting demo rows. That does not empty a volume that already
has them. See [USER-GUIDE.md](USER-GUIDE.md#the-demo-catalogue).

Wait for the API to report ready, then open the interface:

```sh
until curl -sf http://localhost:9001/api/health/ready >/dev/null; do sleep 3; done
printf 'Open the Hub in your browser: http://localhost:9000\n'
```

| what | where |
|---|---|
| Web interface | <http://localhost:9000> |
| API | <http://localhost:9001> |
| Interactive API docs | <http://localhost:9001/api/docs> |
| Published signing keys | <http://localhost:9001/.well-known/hub-keys> |
| S3 API, SeaweedFS (object storage) | <http://localhost:9010> |

Open <http://localhost:9000> in a browser. The web root sends you to the sign-in
page. Sign in as `admin@localhost` with `admin-change-me`, or as the read-only
demo user `demo@localhost` with `demo-change-me`, and you land on the
dashboard with the catalogue counts. The [product tour](PRODUCT-TOUR.md) shows
each screen. Those are the compose defaults; if
you copied `.env.example` to `.env` and changed them, use yours. They are
development credentials and the API refuses to boot with them unless
`ALLOW_INSECURE_DEFAULTS=true`, which the development compose sets on purpose.

Confirm which edition you are talking to:

```sh
curl -s http://localhost:9001/api/v1/edition | python3 -m json.tool
```

`"edition": "community"` means Commercial routes will answer HTTP 403. That is
the intended behaviour, not a fault. See [EDITIONS.md](EDITIONS.md).

Stop everything later with `make down`, or `docker compose down -v` if you also
want the Postgres and object-store volumes gone.

## 2. What the seed put there

After login (next section), a first list of models looks like this. Measured
28 August 2026 against a fresh volume started from `.env.example` (`SEED_DEMO`
was `true` in the API container). Identifiers change on every clone; names and
counts should not.

```text
GET /api/v1/models?limit=50
total=3
names=finance-risk-model, demo-llm-13b, demo-embedding-small
```

```text
GET /api/v1/models/{id}/versions   # finance-risk-model
total=2
versions=1.0, 1.1
content_kind=none on both  (no checksum, no receipt)
```

The rest of the seeded catalogue, same run:

```text
datasets     total=3  customer_support_dataset, lead_training_data, product_faq_dataset
prompts      total=3  sales_email_prompt, support_summary_prompt, risk_assessment_prompt
applications total=1  fraud-detection-service
tools        total=2  salesforce_connector, email_api
artifacts    total=1  finance-model-weights-v1
modules      total=0
```

A Commercial organisation list on this Community boot refused as expected:

```text
GET /api/v1/enterprise/organizations
HTTP/1.1 403 Forbidden
{"detail":"This feature requires the Commercial Edition. See docs/EDITIONS.md."}
```

That 403 is the edition boundary, not something the seed plants. The seed also
does not attach bytes, verify a checksum, write a lineage edge, or issue a
custody receipt. The steps below still create `quickstart-classifier` so you
see those for real. Every seeded asset, the two users, and how to return to an
empty volume are in [USER-GUIDE.md](USER-GUIDE.md#the-demo-catalogue).

## 3. Get a token

Everything below uses the REST API directly so you can see exactly what is
happening. Login takes form-encoded fields, not JSON.

```sh
export HUB=http://localhost:9001
TOKEN=$(curl -s -X POST "$HUB/api/v1/auth/login" \
  -d 'username=admin@localhost' \
  -d 'password=admin-change-me' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
echo "${TOKEN:0:12}…"
```

For scripts and CI you would mint an **API key** instead and send it as
`X-API-Key`. In Community only an admin can mint keys, and a key acts as the
user who minted it:

```sh
curl -s -X POST "$HUB/api/v1/auth/api-keys" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name": "quickstart"}'
```

The plaintext key is returned once, at creation, and never again.

## 4. Register an asset

Only `name` is required. Everything else is optional metadata you can fill in
later or through the interface.

```sh
MODEL_ID=$(curl -s -X POST "$HUB/api/v1/models" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
        "name": "quickstart-classifier",
        "description": "First model registered from the quickstart",
        "owner": "platform-team",
        "tags": ["quickstart", "demo"]
      }' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')
echo "model $MODEL_ID"
```

An asset is a stable identity. The things that change over time live on
versions, so create one:

```sh
VERSION_ID=$(curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"version": "1.0.0", "framework": "pytorch", "task": "classification"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')
echo "version $VERSION_ID"
```

The same shapes work for `datasets`, `prompts`, `applications`, `tools`,
`artifacts` and `modules`. See [USER-GUIDE.md](USER-GUIDE.md).

## 5. Attach content

Make a file and upload it. The Hub streams it into object storage, computes a
SHA-256 over what it actually stored, and records the size and content type.

```sh
echo "quickstart model weights placeholder" > /tmp/quickstart-model.bin

curl -s -X POST \
  "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/upload" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@/tmp/quickstart-model.bin" | python3 -m json.tool
```

The response carries `content_kind: "uploaded"`, a `storage_path`, the
`file_size` and the `checksum_sha256`. Compare that checksum against your own:

```sh
shasum -a 256 /tmp/quickstart-model.bin
```

They must match. If they do not, the Hub stored something other than what you
sent, which is precisely the failure this field exists to expose.

You do not have to hand over the bytes. A version can instead record an
external URI, a served endpoint, a reference to an existing artefact, or a
small inline body. Which of those the Hub takes custody of is a policy
decision, covered in [USER-GUIDE.md](USER-GUIDE.md#content-custody).

## 6. Verify the content

Verification is a separate, repeatable operation. It re-reads the stored object
and recomputes the digest rather than trusting the value in the database.

```sh
curl -s -X POST \
  "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/verify" \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Look for `"ok": true` and `"checksum_match": true`. A successful verification
also stamps `checksum_verified_at` on the version and writes a
`content.verify` audit event, so you can later show when the check last passed
and who ran it:

```sh
curl -s "$HUB/api/v1/audit/events?limit=5" \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

## 7. Verify a custody receipt from published keys

A checksum tells you the bytes did not change in storage. A **custody receipt**
tells a third party that *this* Hub vouched for *that* checksum, and lets them
confirm it without asking the Hub to be honest about it.

The Hub holds an Ed25519 identity, signs the ASCII string `sha256:<hex>` with
it, and publishes the public half at a well-known path. Look at the key
document first:

```sh
curl -s "$HUB/.well-known/hub-keys" | python3 -m json.tool
```

Now produce a receipt and verify it. Install `cryptography` and `httpx` on the
host first if you do not have them.

```sh
python3 -m pip install "cryptography==46.0.7" "httpx==0.26.0"

AHUB_ADMIN_PASSWORD=admin-change-me python3 examples/create_custody_receipt.py \
  --hub-url "$HUB" \
  --output /tmp/custody-receipt.json
```

That script creates a module, adds a version, uploads a small package and
writes out three fields only: `checksum_sha256`, `signature_b64` and
`signing_key_id`.

One thing to know before you run the verifier. In this release the Hub signs
automatically on the URI-ingest custody path, where the retrieval worker pulls
bytes from a source URI and hashes them. A direct multipart upload records a
checksum but does not sign it by itself, so on a fresh demo stack
`signature_b64` will be `null`. Sign it with the Hub's own identity, inside the
container that holds the key:

```sh
docker compose exec -T api python -c "
import json, sys
from app.core.custody import sign_checksum
receipt = json.load(open('/dev/stdin'))
sig, kid = sign_checksum(receipt['checksum_sha256'])
print(json.dumps({'signature_b64': sig, 'signing_key_id': kid}))
" < /tmp/custody-receipt.json > /tmp/custody-signature.json

python3 - <<'PY'
import json
receipt = json.load(open('/tmp/custody-receipt.json'))
receipt.update(json.load(open('/tmp/custody-signature.json')))
json.dump(receipt, open('/tmp/custody-receipt.json', 'w'), indent=2)
print('receipt signed by', receipt['signing_key_id'])
PY
```

Then verify, using nothing but the receipt and the public URL:

```sh
python3 examples/verify_custody.py /tmp/custody-receipt.json --hub-url "$HUB"
```

```text
Custody receipt verified
```

![verify_custody.py accepts a good receipt, then fails with InvalidSignature after one character is changed](img/verify-terminal.svg)

That is the whole claim. `examples/verify_custody.py` has no database access, no
session, and no local copy of any key. It fetches `/.well-known/hub-keys`,
picks the key whose `kid` matches the receipt, and checks the Ed25519 signature
over `sha256:<checksum>`. Change one hex character in the receipt and re-run it:
you get `cryptography.exceptions.InvalidSignature` and a non-zero exit.

On the demo stack the signing key is generated inside the API container, so
recreating that container changes the key and earlier receipts stop verifying;
section 8 explains how to keep it.

The equivalent scripted flow, which is what CI runs, is
`scripts/sign_custody_receipt_in_stack.py` against the isolated test stack.

## 8. About the demo stack's key identifier

The demo compose sets no `HUB_SIGNING_*` values, so the API generates a key on
first boot and publishes it under an identifier beginning `hub-dev-`. That is
fine for this walkthrough and it is why `examples/verify_custody.py` worked.

That generated key is written to `.aihub/hub_signing_ed25519.pem` inside the
API container's own filesystem (`/app/.aihub`). The development compose file
mounts no volume there and forwards no `HUB_SIGNING_*` variables. Recreating
the API container, for example after `docker compose down` or when `make demo`
rebuilds the image, generates a new key with a new `hub-dev-` identifier, and
receipts signed under the old one stop verifying. Stopping and starting the same
container keeps the key. To keep a key across recreation, set
`HUB_SIGNING_KEY_B64URL`, `HUB_PUBLIC_KEY_B64URL` and `HUB_SIGNING_KID`, or
persist the file by mounting a volume at `/app/.aihub` (the production compose
file does this with its `hubsigning` volume; `HUB_SIGNING_KEY_PATH` changes the
file location). Neither is wired into the development compose file, so you would
have to add it yourself.

It is deliberately **not** fine for anything else. The published-keys gate
refuses a generated development identifier outright:

```sh
python3 scripts/assert_hub_keys.py \
  --url "$HUB/.well-known/hub-keys" \
  --expected-kid hub-prod-2026
```

```text
hub-keys assertion failed: generated development kid is forbidden: hub-dev-…
```

The same gate refuses an HTML response, a redirect, an empty key list and a
document that does not publish the identifier you named. Before anyone outside
your team relies on your receipts, configure a real key: set
`HUB_SIGNING_KEY_B64URL`, `HUB_PUBLIC_KEY_B64URL` and `HUB_SIGNING_KID`, back up
the private half, and re-run the gate with your own `--expected-kid`. See
[DOCKER.md](DOCKER.md#docker-composeprodyml-production).

## Where to go next

| you want to | read |
|---|---|
| understand the seven asset families, versions, lineage and audit | [USER-GUIDE.md](USER-GUIDE.md) |
| register a prompt, a module or an agent | [prompt templates](tutorials/prompt-templates.md), [module approval](tutorials/module-approval.md), [agent application](tutorials/agent-application.md) |
| run the stack properly, or in production | [DOCKER.md](DOCKER.md) |
| look up an environment variable | [CONFIGURATION.md](CONFIGURATION.md) |
| back up, restore or upgrade | [BACKUP-AND-UPGRADE.md](BACKUP-AND-UPGRADE.md) |
| gate your own pipeline on a Hub you do not control | [CONSUMER-CI.md](CONSUMER-CI.md) |
| add a storage backend or extend the Hub | [EXTENDING.md](EXTENDING.md) |
| look up an endpoint | [API-REFERENCE.md](API-REFERENCE.md) |
| know what is measured and what is not | [MEASURED-REPORT.md](MEASURED-REPORT.md) |
| fix something that broke | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) |
