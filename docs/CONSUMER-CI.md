# Using AI Asset Hub from your CI/CD pipeline

This is the canonical explanation. The runnable files live in
[`examples/ci-cd/`](../examples/ci-cd/) and
[`examples/consumer-ci-gate.sh`](../examples/consumer-ci-gate.sh), and that
directory's README is an index rather than a second set of instructions.

![An artefact and its receipt reach a verify step: if the signature checks out the deployment continues, and if not the build stops](img/ci-gate.svg)

There are two distinct jobs a pipeline does with a Hub, and it is worth keeping
them apart.

**Publishing.** Your build registers an asset, creates a version, attaches
content and moves the lifecycle forward. This needs write credentials.

**Consuming.** Your build depends on something the Hub holds, and refuses to
proceed unless the provenance checks out. This needs no credentials at all,
which is the interesting part: a consumer gate can run in a pipeline that has
no access to your Hub's data.

## Contents

- [Credentials and variables](#credentials-and-variables)
- [The consumer gate](#the-consumer-gate)
- [Verifying a custody receipt](#verifying-a-custody-receipt)
- [Publishing from a pipeline](#publishing-from-a-pipeline)
- [Gating a deployment on provenance](#gating-a-deployment-on-provenance)
- [Things to avoid](#things-to-avoid)
- [Further reading](#further-reading)

## Credentials and variables

| variable | what it is | how to store it |
|---|---|---|
| `AHUB_BASE_URL` | API root, for example `https://hub.example.com` | ordinary variable |
| `AHUB_API_KEY` | API key created by an admin | masked secret, publishing only |
| `AHUB_EXPECTED_KID` | signing key identifier you expect to see published | ordinary variable |

API keys go in the `X-API-Key` header. They are not bearer tokens and they are
not interchangeable with a login session. Create them in the web interface
under Settings, API keys, or with `POST /api/v1/auth/api-keys`. In Community
only an admin can create a key, and the key carries that admin's full rights;
keys cannot be scoped. Give each pipeline its own key, keep it in a masked
secret, and rotate it on a schedule you decide.

A consumer gate needs only `AHUB_BASE_URL` and `AHUB_EXPECTED_KID`. Neither is
a secret.

## The consumer gate

`examples/consumer-ci-gate.sh` is deliberately small. It confirms the target is
the edition you think it is, then confirms the published key document contains
the key identifier you expect.

```sh
AHUB_BASE_URL=https://hub.example.com \
AHUB_EXPECTED_KID=hub-prod-2026 \
./examples/consumer-ci-gate.sh
```

It calls `GET /api/v1/edition`, asserts `edition == "community"`, and then runs
`scripts/assert_hub_keys.py` against `/.well-known/hub-keys`. That second check
is stricter than it looks. It refuses an HTML response, a redirect, any status
other than 200, invalid JSON, an empty key list, a generated `hub-dev-`
identifier, and a key document that does not publish the identifier you named.

The HTML case is the one that bites in practice. A proxy misrouted so that the
frontend's 404 page answers `/.well-known/hub-keys` looks fine to a casual
`curl` and would silently break every consumer verifying receipts against that
URL.

If your Hub is Commercial, change the edition assertion. The gate is short
enough to read and adapt in one sitting.

### Wiring it in

GitHub Actions:

```yaml
- uses: actions/checkout@v4
- run: ./examples/consumer-ci-gate.sh
  env:
    AHUB_BASE_URL: ${{ vars.AHUB_BASE_URL }}
    AHUB_EXPECTED_KID: ${{ vars.AHUB_EXPECTED_KID }}
```

GitLab CI:

```yaml
verify-hub:
  image: python:3.12
  script:
    - ./examples/consumer-ci-gate.sh
```

Azure Pipelines:

```yaml
steps:
  - checkout: self
  - script: ./examples/consumer-ci-gate.sh
    env:
      AHUB_BASE_URL: $(AHUB_BASE_URL)
      AHUB_EXPECTED_KID: $(AHUB_EXPECTED_KID)
```

## Verifying a custody receipt

The gate above proves the Hub publishes the key you expect. Verifying a receipt
proves a specific artefact is the one the Hub signed.

```sh
pip install cryptography
python examples/verify_custody.py receipt.json --hub-url "$AHUB_BASE_URL"
# Custody receipt verified
```

The verifier takes a three-field receipt (`checksum_sha256`, `signature_b64`,
`signing_key_id`) and a public URL. It has no database access, no session and
no server-local key material, which is what makes the receipt portable evidence
rather than a claim the server makes about itself. On a mismatch it exits
non-zero with a `cryptography.exceptions.InvalidSignature` traceback; the exit
code is correct and safe to gate on, though the message is a known rough edge.

Carry the receipt alongside the artefact as a build output, and verify it in
the pipeline that consumes the artefact rather than the one that produced it.
Verifying your own output proves very little.

## Publishing from a pipeline

The runnable publisher files, their variables, exact five-step sequence and
the two current SDK caveats live beside the recipes in
[`examples/ci-cd/README.md`](../examples/ci-cd/README.md). That is the
operational starting point. This document stays with the longer trust model:
what the receipt proves, why production and consumption should be separate,
and what a deployment gate must refuse.

## Gating a deployment on provenance

The pattern worth adopting: publish in the build pipeline, verify in the deploy
pipeline, and give the deploy pipeline no write credentials.

1. Build produces an artefact and a custody receipt, and attaches both as build
   outputs.
2. Deploy runs `examples/consumer-ci-gate.sh` to confirm the Hub is the one you expect
   and publishes the key you expect.
3. Deploy runs `examples/verify_custody.py` against the receipt.
4. Deploy checks that the version's `lifecycle_status` is `published`, and
   refuses on `deprecated` or `retired`.
5. Only then does it ship.

Step four costs one `GET` and catches the case nobody plans for: a model
retired in the registry on Friday and deployed from a stale pipeline on Monday.

## Things to avoid

Do not embed a Hub URL or a key identifier in a container image; a gate you
cannot repoint is a gate you will eventually bypass. Do not skip the gate on a
"hotfix" path, because that is the path an attacker would choose. Do not verify
a receipt against a key document fetched from the same place that supplied the
receipt without checking the key identifier, since the point of
`AHUB_EXPECTED_KID` is to pin what you trust.

## Further reading

- [QUICKSTART.md](QUICKSTART.md) for the same flow by hand, once, before you
  automate it
- [USER-GUIDE.md](USER-GUIDE.md) for lifecycle, content custody and API keys in
  full
- [API-REFERENCE.md](API-REFERENCE.md) for the HTTP surface
- [../sdk/python/README.md](../sdk/python/README.md) for the client and the
  `ahub` CLI
- [MEASURED-REPORT.md](MEASURED-REPORT.md) for what each gate prints when it
  refuses
