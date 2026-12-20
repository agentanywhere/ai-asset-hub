# Sign and verify custody receipts

**Goal:** give the Hub a signing identity that survives redeploys, produce a
custody receipt for stored content, and verify it from anywhere using only the
receipt and the Hub's public URL.

**Prerequisites:** OpenSSL and Python 3 on the machine where you generate the
key; Python with `cryptography` wherever you verify. Background on what is
signed and why: [Custody and receipts](../explanation/custody-and-receipts.md).

A receipt is three fields:

```json
{"checksum_sha256": "<64 hex characters>", "signature_b64": "<base64>", "signing_key_id": "hub-<name>"}
```

The signature is Ed25519 over the ASCII string `sha256:<checksum_sha256>`. The
matching public key is published, without authentication, at
`/.well-known/hub-keys`.

## Contents

- [1. Generate a signing key](#1-generate-a-signing-key)
- [2. Give the key to the API](#2-give-the-key-to-the-api)
- [3. Check what the Hub publishes](#3-check-what-the-hub-publishes)
- [4. Produce a receipt](#4-produce-a-receipt)
- [5. Verify a receipt](#5-verify-a-receipt)
- [6. Rotate the key](#6-rotate-the-key)
- [Check that it worked](#check-that-it-worked)
- [If it did not work](#if-it-did-not-work)

## 1. Generate a signing key

Ed25519, DER, base64url without padding. `backend/tests/unit/test_signing.py`
runs this exact procedure against the application's key loader.

```sh
openssl genpkey -algorithm ED25519 -out hub_signing_private.pem
chmod 600 hub_signing_private.pem

B64URL="import base64,sys; print(base64.urlsafe_b64encode(sys.stdin.buffer.read()).rstrip(b'=').decode())"
HUB_SIGNING_KEY_B64URL=$(openssl pkey -in hub_signing_private.pem -outform DER | python3 -c "$B64URL")
HUB_PUBLIC_KEY_B64URL=$(openssl pkey -in hub_signing_private.pem -pubout -outform DER | python3 -c "$B64URL")
printf 'HUB_SIGNING_KEY_B64URL=%s\nHUB_PUBLIC_KEY_B64URL=%s\nHUB_SIGNING_KID=prod-2026\n' \
  "$HUB_SIGNING_KEY_B64URL" "$HUB_PUBLIC_KEY_B64URL"
```

Choose a `HUB_SIGNING_KID` that means something to you. The Hub publishes it
with a `hub-` prefix, so `prod-2026` becomes `hub-prod-2026`. Back up
`hub_signing_private.pem` in your secret store now, before the first receipt.

## 2. Give the key to the API

**Production Compose:** put the three lines in the `.env` beside
`docker-compose.prod.yml`, which forwards them to the API, then recreate the
API container:

```sh
docker compose -f docker-compose.prod.yml up -d api
```

**Development Compose:** `docker-compose.yml` does not forward any
`HUB_SIGNING_*` variable. Add them through a Compose override file at the
repository root, which Compose merges automatically. Keep that file out of
version control; it holds a private key.

```yaml
# docker-compose.override.yml
services:
  api:
    environment:
      HUB_SIGNING_KEY_B64URL: ${HUB_SIGNING_KEY_B64URL}
      HUB_PUBLIC_KEY_B64URL: ${HUB_PUBLIC_KEY_B64URL}
      HUB_SIGNING_KID: ${HUB_SIGNING_KID}
```

Put the three values in `.env`, then run `docker compose up -d api`.

**Helm:** set `signing.existingSecret` to a Secret holding the three
variables, or `signing.privateKeyB64url`, `signing.publicKeyB64url` and
`signing.kid`; see [Deploy with Helm](deploy-with-helm.md#3-choose-how-the-signing-key-is-supplied).

If the values are missing or cannot be decoded, the API does not fail. It logs
a warning, falls back to a key file at `HUB_SIGNING_KEY_PATH` and, if there is
none, generates a key and publishes it as `hub-dev-<fingerprint>` with
`"dev": true`. Step 3 is how you notice. (A value that decodes to a key of the
wrong type is refused with an error instead.)

## 3. Check what the Hub publishes

```sh
curl -s https://hub.example.com/.well-known/hub-keys | python3 -m json.tool
python3 scripts/assert_hub_keys.py \
  --url https://hub.example.com/.well-known/hub-keys \
  --expected-kid hub-prod-2026
```

The document has `"spec": "hub-keys/1"`, an `issuer` (the `FRONTEND_BASE_URL`),
and one entry in `keys` with `kid`, `algorithm` (`ed25519`), `publicKeyB64Url`
and `publicKeyPem`. The assertion refuses an HTML page, a redirect, an empty
key list, a generated `hub-dev-` key, and a document without your `kid`.

## 4. Produce a receipt

There are two ways, depending on how the content arrived.

**The Hub fetched it (signed automatically).** When you attach an `http` or
`https` URI and custody applies, the Hub downloads the bytes, hashes them,
stores them and signs the digest in the same request. Custody applies by
default to models, datasets, modules and artefacts, or when you send
`"custody_mode": "custody"`:

```sh
curl -s -X POST "$HUB/api/v1/models/$MODEL_ID/versions/$VERSION_ID/content/external-uri" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"uri": "https://downloads.example.com/model.bin", "custody_mode": "custody"}' \
  | python3 -c 'import json,sys; v=json.load(sys.stdin); c=v["metadata"]["custody"]; print(json.dumps({"checksum_sha256": v["checksum_sha256"], "signature_b64": c["signature_b64"], "signing_key_id": c["signing_key_id"]}))' \
  > receipt.json
```

For models, datasets, applications, tools, prompts and artefacts the signature
is stored in the version's `metadata.custody` block; module versions also carry
`signature_b64` and `signing_key_id` as fields. The source must be reachable
from the API and must not resolve to a private, loopback or link-local address
unless `URL_GUARD_ALLOW_PRIVATE=true`. Retrieval happens inside the request,
so a large file keeps the request open until it is stored.

**You uploaded it (sign explicitly).** A direct upload records a checksum but
is not signed. Sign the checksum with the Hub's own key, inside the API
container, from the repository root:

```sh
printf '{"checksum_sha256": "%s"}' "$CHECKSUM" > receipt.json
docker compose exec -T api python -c "
import json, sys
from app.core.custody import sign_checksum
receipt = json.load(sys.stdin)
receipt['signature_b64'], receipt['signing_key_id'] = sign_checksum(receipt['checksum_sha256'])
print(json.dumps(receipt))
" < receipt.json > receipt.signed.json
```

`$CHECKSUM` is the `checksum_sha256` from the upload response. Add
`-f docker-compose.prod.yml` (and the `AIHUB_IMAGE_*` variables) for a
production stack. Signing runs only where the private key is, which is the
point: nobody without access to the API container can sign.

**On the isolated test stack,** the same flow is scripted, and it is what the
release evidence uses. The stack's fixed test key publishes as
`hub-aihub-test-2026`:

```sh
AHUB_TEST_EDITION=community ./scripts/test_stack.sh up core
./scripts/test_stack.sh wait core
python3 -m venv /tmp/aihub-receipt-venv
/tmp/aihub-receipt-venv/bin/pip install "httpx==0.26.0" "cryptography==46.0.7"
# 'TestStackAdmin9!' is the test-stack fixture password, not for real use.
AHUB_ADMIN_PASSWORD='TestStackAdmin9!' \
  /tmp/aihub-receipt-venv/bin/python examples/create_custody_receipt.py \
  --hub-url http://localhost:19001 --output /tmp/custody-receipt.json
python3 scripts/sign_custody_receipt_in_stack.py /tmp/custody-receipt.json
/tmp/aihub-receipt-venv/bin/python examples/verify_custody.py \
  /tmp/custody-receipt.json --hub-url http://localhost:19001
./scripts/test_stack.sh down
```

## 5. Verify a receipt

Anyone can run this. It needs only Python with `cryptography`, the receipt and
the Hub's public URL:

```sh
python3 -m pip install "cryptography==46.0.7"
python3 examples/verify_custody.py receipt.signed.json --hub-url https://hub.example.com
```

```text
Custody receipt verified
```

`examples/verify_custody.py` fetches `/.well-known/hub-keys`, picks the key
whose `kid` equals the receipt's `signing_key_id`, and checks the signature
over `sha256:<checksum>`. To tie the receipt to a file you hold, also compare
the checksum:

```sh
shasum -a 256 model.bin
```

The digest must equal `checksum_sha256` in the receipt.

For modules there is also an in-Hub check against a public key you supply:
`POST /api/v1/modules/{id}/versions/{version_id}/verify-signature` with
`{"algorithm": "ed25519", "public_key_pem": "…"}` returns `valid`, `message`
and `detail`.

## 6. Rotate the key

The key document publishes exactly one key. The moment you rotate, receipts
signed under the old `kid` can no longer be verified from
`/.well-known/hub-keys`. Rotate deliberately:

1. Publish the old public key (`publicKeyPem` from the current key document)
   somewhere your verifiers can reach, and tell them before you rotate.
2. Generate a new key and a new `HUB_SIGNING_KID` (step 1).
3. Replace the three values and recreate the API container.
4. Re-run the assertion with the new `--expected-kid`.

Old receipts can then only be checked against the archived public key, not
with `examples/verify_custody.py` as it stands.

## Check that it worked

- `scripts/assert_hub_keys.py` passes with your `--expected-kid`.
- `examples/verify_custody.py` prints `Custody receipt verified`.
- Change one hex character of `checksum_sha256` in a copy of the receipt and
  verify again: it exits non-zero with `cryptography.exceptions.InvalidSignature`.

## If it did not work

| what you see | cause and fix |
|---|---|
| `generated development kid is forbidden: hub-dev-…` | the API did not receive or could not parse your key; check the three variables reached the container (`docker compose exec api env`) and the API log for `failed to parse HUB_SIGNING_*` |
| `response is HTML, not a Hub key document` | a proxy or the frontend answers `/.well-known/hub-keys`; route it to the API ([reverse proxy guide](put-behind-a-reverse-proxy.md)) |
| `StopIteration` from `examples/verify_custody.py` | no published key has the receipt's `signing_key_id`: the key was rotated, or the receipt came from another Hub |
| `InvalidSignature` | the receipt was altered, or it was signed by a different key with the same identifier |
| `signature_b64` is `null` | the content was uploaded directly; sign it explicitly (step 4) |
| HTTP 503 `key-load-failed` from `/.well-known/hub-keys` | the API cannot load or persist its key; see [Troubleshooting](../TROUBLESHOOTING.md#the-api-cannot-write-its-signing-keystore) |
