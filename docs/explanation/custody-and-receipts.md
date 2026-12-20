# Custody and receipts

This page explains what the Hub means by custody, what a custody receipt
proves and what it does not, how anyone can verify one, and how the signing key
lives and dies. The steps are in
[Sign and verify custody receipts](../how-to/sign-and-verify-custody-receipts.md).

![A file is hashed and signed by the Hub; the three-field receipt is then checked by anyone with the public key, and fails if one character changes](../img/custody-receipt.svg)

## Contents

- [Custody: holding the bytes, or only a pointer](#custody-holding-the-bytes-or-only-a-pointer)
- [Checksums: the bytes did not change in storage](#checksums-the-bytes-did-not-change-in-storage)
- [Receipts: a third party can check what the Hub vouched for](#receipts-a-third-party-can-check-what-the-hub-vouched-for)
- [The key lifecycle](#the-key-lifecycle)
- [Why it is shaped this way](#why-it-is-shaped-this-way)

## Custody: holding the bytes, or only a pointer

A version can carry content in six ways (`content_kind`): `uploaded` bytes the
Hub stores, an `external_uri`, an `artifact_ref` to another artefact in the
Hub, `inline` text, an `endpoint`, or `none`. Only `uploaded` (and, trivially,
`inline`) means the Hub holds the content.

"We have the model" and "we have a URL that claimed to be the model last March"
are different statements. The Hub keeps them apart on purpose, so that a
version never implies more than the Hub can show.

When content arrives as a URI, a **custody mode** decides whether the Hub fetches
and keeps a copy (`backend/app/core/custody.py`):

| mode | effect |
|---|---|
| `custody` | the Hub fetches the bytes, hashes them, stores them and signs the digest |
| `reference` | the Hub records the URI and stores nothing |
| `tiered` (the default) | `custody` for models, datasets, modules and artefacts; `reference` for prompts, applications and tools |

The effective mode is the first one set, in this order: the request's
`custody_mode`, the version's `custody_mode` column, the version metadata,
a model's `governance_attestation`, the organisation default (Commercial), and
`DEFAULT_CUSTODY_MODE`.

Two limits apply. The retrieval worker fetches only `http` and `https`; an
`s3://`, `hf://` or `oci://` URI with custody intended is kept as a pointer and
marked `retrieval_status: "unsupported_scheme"`. And the source must pass the
outbound URL guard, which refuses private, loopback, link-local and reserved
addresses after resolving the host.

## Checksums: the bytes did not change in storage

For every uploaded or fetched object the Hub computes SHA-256 over the bytes it
actually stored, not over what the client claimed. `POST …/content/verify`
re-reads the object, recomputes the digest, stamps `checksum_verified_at` when
it matches, and writes a `content.verify` audit event. That detects silent
corruption or tampering in object storage, as seen by the Hub.

## Receipts: a third party can check what the Hub vouched for

A checksum lives in the Hub's own database, so on its own it asks you to trust
the Hub. A **custody receipt** removes that dependency for one fact: that this
Hub's key signed this digest.

```json
{"checksum_sha256": "38a2…74", "signature_b64": "…", "signing_key_id": "hub-prod-2026"}
```

- **What is signed:** the ASCII bytes `sha256:` followed by the 64 hex
  digits of the checksum (`sign_checksum` in `backend/app/core/custody.py`).
- **With what:** Ed25519, using the Hub's identity from
  `backend/app/core/signing.py`. This is not the JWT `SECRET_KEY` and not an
  HMAC.
- **Where the public key is:** `GET /.well-known/hub-keys`, unauthenticated,
  with CORS open, as a `hub-keys/1` document listing `kid`, `algorithm`,
  `publicKeyB64Url` and `publicKeyPem`.
- **How to verify:** `examples/verify_custody.py` fetches the key document,
  picks the key whose `kid` equals `signing_key_id`, and verifies the signature.
  It has no database access, no session and no server-side key material. That
  independence is the point: a receipt is portable evidence, not a claim the
  server makes about itself.

### What a receipt proves, and what it does not

| it proves | it does not prove |
|---|---|
| the holder of the private key for `signing_key_id` signed that digest | when it was signed; the receipt carries no timestamp |
| a file whose SHA-256 equals `checksum_sha256` is the file the Hub vouched for | which asset, version or name the digest belongs to; the receipt carries only the digest |
| nobody changed the digest or the signature since | that the content is safe, licensed or what its metadata says |
| | anything about a pointer (`external_uri`, `endpoint`) the Hub never fetched |

Bind the receipt to its context yourself: keep it next to the artefact, record
the asset and version ids with it, and compare the file's digest with
`checksum_sha256` before trusting the signature.

### When the Hub signs

- **Automatically** when it fetches a URI into custody. The signature and key
  id go into the version's `metadata.custody` block (and module versions'
  `signature_b64` and `signing_key_id` fields).
- **Not automatically** for a direct upload or a presigned upload. Only the
  URI-ingest retrieval worker signs automatically. A direct upload records the
  SHA-256 the Hub computed while storing the bytes. A presigned upload records
  only the checksum the client supplies at commit, or none: the Hub never sees
  those bytes in transit, and `…/content/verify` recomputes the digest and
  compares it with the recorded value without replacing it. Signing either
  kind is an explicit step run inside the API container (`sign_checksum`),
  because only that container holds the key.
- **Modules** can also carry a signature produced elsewhere, through
  `PATCH …/supply-chain`, and the Hub can check it against a public key you
  supply with `POST …/verify-signature`.

## The key lifecycle

```mermaid
stateDiagram-v2
    [*] --> Configured: signing variables set and valid
    [*] --> FromFile: no env key, key file present
    [*] --> Generated: no env key, no key file
    Generated --> FromFile: written to HUB_SIGNING_KEY_PATH
    Configured --> Rotated: operator replaces the values
    Rotated --> Configured
```

| state | published `kid` | survives |
|---|---|---|
| configured from `HUB_SIGNING_KEY_B64URL`, `HUB_PUBLIC_KEY_B64URL`, `HUB_SIGNING_KID` | `hub-<HUB_SIGNING_KID>` | everything, as long as you keep the values |
| loaded from the key file | `hub-dev-<fingerprint>`, marked `"dev": true` | container recreation only if the file is on a volume |
| generated at first use | `hub-dev-<fingerprint>`, marked `"dev": true` | nothing beyond the file it writes |

The development Compose file mounts no volume at the key file's directory, so a
recreated API container generates a new key. The production Compose file
mounts the `hubsigning` volume there. The Helm chart (0.4.0) takes the key
from `signing.existingSecret` or inline values, and otherwise keeps a generated
key on a retained PersistentVolumeClaim and allows only one API replica.
`scripts/assert_hub_keys.py` refuses any `hub-dev-` key, because
a key that can vanish with a container cannot anchor a receipt that someone
will check next year.

**Rotation.** The key document publishes exactly one key. After rotation, a
receipt signed under the old `kid` cannot be verified from
`/.well-known/hub-keys`; only from an archived copy of the old public key.
Rotate rarely and on purpose, publish the old key where verifiers can reach
it, and tell them first.

**Loss.** If you lose the private key, data still loads, but the Hub can no
longer sign under that identity, and once the key document changes no earlier
receipt verifies from it. Back up the private half before the first receipt.

## Why it is shaped this way

- **Asset type, not size, picks the default mode.** Many upstream URIs do not
  reveal a reliable size before transfer, so a size threshold could decide
  differently on two attempts. Asset type is stable and matches what a
  residency statement is about.
- **Deterministic object keys.** A URI ingest writes to
  `custody/{type}/{version_id}/blob`, so a retry overwrites the same key rather
  than leaving an orphan.
- **Verification is a Community feature and stays one.** The edition boundary
  never moves a security primitive such as signature verification behind the
  Commercial gate (`backend/app/core/edition.py`).
