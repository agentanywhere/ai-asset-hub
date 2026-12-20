# CI/CD recipes

These are runnable starting points for publishing an asset from a build
pipeline. Read the file for your CI system, replace the example Hub URL, and
store the API key in that system's secret store.

| file | platform |
|---|---|
| `examples/ci-cd/github-actions.yml` | GitHub Actions |
| `examples/ci-cd/gitlab-ci.yml` | GitLab CI/CD |
| `examples/ci-cd/azure-pipelines.yml` | Azure DevOps Pipelines |
| `examples/ci-cd/register-model.sh` | any shell, including Jenkins |

## The two things worth automating

**Publish evidence when the artefact is built.** The build pipeline knows the
source revision, version and exact bytes. It should register the asset, create
the version, upload those bytes, ask the Hub to verify the stored checksum and
move the version to `published`. Reconstructing that evidence during a later
deployment loses the link to the build that produced it.

**Verify evidence before deployment.** The deploy pipeline should independently
check the Hub identity, expected signing key, receipt signature, checksum and
lifecycle state. It should use read-only credentials. A producer verifying its
own claim is useful diagnostics; an independent consumer refusing an invalid
claim is a release control.

The consumer-side implementation is
[`examples/consumer-ci-gate.sh`](../consumer-ci-gate.sh). The longer threat
model, custody-receipt format and separation-of-duties discussion are in
[docs/CONSUMER-CI.md](../../docs/CONSUMER-CI.md).

## Required variables

Every publisher recipe expects:

```sh
AHUB_BASE_URL=https://hub.example.com
AHUB_API_KEY=<editor-or-admin-api-key>
```

Keep `AHUB_API_KEY` in the CI platform's encrypted secret store. Do not put it
in a repository variable, image layer or generated receipt. The plaintext API
key is shown only once when it is created.

The deploy-side gate additionally expects `AHUB_EXPECTED_KID`, the trusted
identifier published at `/.well-known/hub-keys`. Pinning the identifier stops a
compromised endpoint from substituting both a receipt and a different key.

## What each publisher recipe does

The recipes deliberately follow the same sequence:

1. install the SDK from `sdk/python`;
2. create or locate a model;
3. create a version tied to the build revision;
4. upload the built file and verify the stored checksum;
5. transition the version to `published`.

The SDK is not on PyPI. Pin a reviewed repository tag or commit when installing
it remotely. A checkout can use `pip install ./sdk/python`.

Lifecycle transition uses the REST API. The current CLI offers lifecycle names
that do not match the API's four-state contract, so the recipes do not call
`ahub version-lifecycle`. This is deliberate, not an example to simplify later.

## Before copying a recipe

Use immutable asset versions, make the pipeline fail on every non-2xx response,
and upload the receipt beside the artefact. Do not add a fallback that continues
when the Hub is unavailable. If the registry is a release gate, unavailable
evidence means the release waits.

The usage header in `examples/ci-cd/register-model.sh` gives the shell recipe's
two positional arguments. For endpoint details, see
[docs/API-REFERENCE.md](../../docs/API-REFERENCE.md).
