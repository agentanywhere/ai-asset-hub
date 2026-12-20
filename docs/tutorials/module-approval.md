# Publish a module through approval

Modules are packages that other people install, so they are the one family with a
gate: nobody can download a new version until an admin has approved it. In this
tutorial you package a small module, attach a bill of materials, sign it, watch
the Hub refuse to hand it out, and then approve it.

Allow about ten minutes.

**Tested.** Every command and reply on this page was run against a Community Hub on
20 December 2026. Identifiers differ on every run, and long replies are
shortened.

## Contents

- [Before you start](#before-you-start)
- [1. Package the module](#1-package-the-module)
- [2. Register and upload it](#2-register-and-upload-it)
- [3. Attach a bill of materials](#3-attach-a-bill-of-materials)
- [4. Sign it as the author](#4-sign-it-as-the-author)
- [5. See the gate refuse it](#5-see-the-gate-refuse-it)
- [6. Approve it](#6-approve-it)
- [7. Download and check it](#7-download-and-check-it)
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

## 1. Package the module

```sh
mkdir -p /tmp/aihub-module && cd /tmp/aihub-module
printf 'def clean(url):\n    return url.split("?")[0]\n' > url_cleaner.py
python3 -m zipfile -c url-cleaner-0.1.0.zip url_cleaner.py
cd - >/dev/null
```

## 2. Register and upload it

```sh
MODULE_ID=$(api POST /modules '{
  "name": "url-cleaner",
  "description": "Removes tracking parameters from links",
  "owner": "ml-platform",
  "tags": ["tutorial"]
}' | field '["id"]')

VERSION_ID=$(api POST "/modules/$MODULE_ID/versions" '{"version": "0.1.0"}' | field '["id"]')

curl -s -X POST "$HUB/api/v1/modules/$MODULE_ID/versions/$VERSION_ID/upload" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@/tmp/aihub-module/url-cleaner-0.1.0.zip;type=application/zip" \
  | python3 -c '
import sys, json
v = json.load(sys.stdin)
print(v["publish_status"], v["file_size"], v["checksum_sha256"][:16])'
```

The first word is `pending_approval`. The other two are the size and the start of
the SHA-256 the Hub computed over what it stored.

## 3. Attach a bill of materials

A software bill of materials (SBOM) tells the reviewer what is inside:

```sh
api PATCH "/modules/$MODULE_ID/versions/$VERSION_ID/supply-chain" '{
  "sbom_json": {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "components": [{"type": "library", "name": "url-cleaner", "version": "0.1.0"}]
  }
}' | field '["sbom_json"]["bomFormat"]'
```

```text
CycloneDX
```

The Hub stores the document you send. It does not generate one or scan it.

## 4. Sign it as the author

The author can sign the package with their own Ed25519 key, so that a reviewer
knows who built it. The signature covers the text `sha256:` followed by the
checksum the Hub recorded. This step needs the `cryptography` package:

```sh
python3 -m pip install "cryptography==46.0.7"
```

Make a key for this exercise, sign the checksum, and keep the two request bodies:

```sh
CHECKSUM=$(api GET "/modules/$MODULE_ID/versions/$VERSION_ID" | field '["checksum_sha256"]')

CHECKSUM="$CHECKSUM" python3 - <<'PY'
import base64, json, os
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

key = Ed25519PrivateKey.generate()
signature = key.sign(f"sha256:{os.environ['CHECKSUM']}".encode())
public_pem = key.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
).decode()

folder = "/tmp/aihub-module/"
with open(folder + "signature.json", "w") as f:
    json.dump({"signature_b64": base64.b64encode(signature).decode(),
               "signing_key_id": "tutorial-author"}, f)
with open(folder + "check.json", "w") as f:
    json.dump({"public_key_pem": public_pem}, f)
PY
```

Attach the signature, then ask the Hub to check it against the author's public
key:

```sh
api PATCH "/modules/$MODULE_ID/versions/$VERSION_ID/supply-chain" \
  "$(cat /tmp/aihub-module/signature.json)" | field '["signing_key_id"]'

api POST "/modules/$MODULE_ID/versions/$VERSION_ID/verify-signature" \
  "$(cat /tmp/aihub-module/check.json)" | field '["valid"]'
```

```text
tutorial-author
True
```

The Hub does not know whose key it is: the reviewer must get the public key from
the author by a route they trust. Approval does not check for a signature either,
so treat it as part of your own review.

## 5. See the gate refuse it

```sh
api GET "/modules/$MODULE_ID/versions/$VERSION_ID/download-url"
```

```json
{"detail":{"detail":"Only approved module versions are downloadable","code":"module.not_approved"}}
```

Publishing is refused too:

```sh
api POST "/modules/$MODULE_ID/versions/$VERSION_ID/lifecycle" '{"status": "published"}'
```

```json
{"detail":{"detail":"Module version must be approved before it can be published","code":"module.approval_required"}}
```

## 6. Approve it

An admin sees every waiting version in one queue:

```sh
api GET /modules/approvals/pending | python3 -c '
import sys, json
for m in json.load(sys.stdin):
    print(m["module_name"], m["version"])'
```

The same decision in the web interface, under Modules:

![A module version waiting for approval, with Approve and Reject buttons](../img/ui/module-approval.png)

```sh
api POST "/modules/$MODULE_ID/versions/$VERSION_ID/approve" | python3 -c '
import sys, json
v = json.load(sys.stdin)
print(v["publish_status"], v["lifecycle_status"])'
```

```text
approved published
```

Approving does both things at once: the version is approved **and** published.
There is no separate publish step. Uploading a different package later puts the
version back to `pending_approval` and `draft`.

In Community an admin can approve a version they uploaded themselves. If you need
two people, make that a rule in your team.

## 7. Download and check it

```sh
URL=$(api GET "/modules/$MODULE_ID/versions/$VERSION_ID/download-url" | field '["url"]')
curl -s "$URL" -o /tmp/aihub-module/downloaded.zip
cmp /tmp/aihub-module/url-cleaner-0.1.0.zip /tmp/aihub-module/downloaded.zip && echo identical
```

```text
identical
```

The link is temporary and works for anyone who has it, so do not put it in a log.

Modules also keep their own history:

```sh
api GET /modules/audit/events | python3 -c '
import sys, json
for e in json.load(sys.stdin)[:5]:
    print(e["action"])'
```

The newest entries are the download and the approval.

## What you did

You packaged a module, showed a reviewer what is in it and who built it, and proved that nobody
could download it before approval. Next:

- [Register an agent application](agent-application.md).
- [Custody and receipts](../explanation/custody-and-receipts.md): the Hub's own
  signature, which an outsider can check.
- [Module routes in the API tour](../reference/api-tour.md).
