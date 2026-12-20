# Measured report: AI Asset Hub Community

*Measurement date: 28 August 2026. Every number below is measured rather than
estimated, and every number carries its scope. Where a figure came from a
different stack, a different edition or a different day, this file says so
instead of letting it read as one clean result.*

## Contents

- [Coverage legend, read this first](#coverage-legend-read-this-first)
- [What is being measured, and what is not](#what-is-being-measured-and-what-is-not)
- [Commands that produced these numbers](#commands-that-produced-these-numbers)
- [CI shape and measured minutes](#ci-shape-and-measured-minutes)
- [Headline numbers](#headline-numbers)
- [Per-module coverage floors that are actually enforced](#per-module-coverage-floors-that-are-actually-enforced)
- [Current Community determinism and the historical four batteries](#current-community-determinism-and-the-historical-four-batteries)
- [The five public gates, and what each one says when it refuses](#the-five-public-gates-and-what-each-one-says-when-it-refuses)
- [Custody proof, in full](#custody-proof-in-full)
- [Limitations, stated before someone else finds them](#limitations-stated-before-someone-else-finds-them)
- [Not yet verified](#not-yet-verified)
- [What would make this report stronger](#what-would-make-this-report-stronger)

## Coverage legend, read this first

| label | meaning |
|---|---|
| **Community, this repository** | measured in this repository's working tree with `EDITION=community`, using only the scripts and compose files published here |
| **Community profile of a shared catalogue** | the same 385-case functional catalogue that the parent stack uses, executed with `--edition community`; cases belonging to Commercial capability are recorded as Not Applicable rather than silently dropped |
| **parent stack** | measured on the enterprise-capable stack that this Community edition was extracted from. Reported because it is the determinism evidence for the harness, not because Community reproduces it |
| **generated coverage artefact** | produced locally by `./scripts/run_combined_coverage.sh gate`; the JSON report is deliberately not tracked |

Unit selection, coverage, the API surface count, the functional profile, the
two fresh-stack determinism batteries and every gate refusal message below are
**Community, this repository**. The older four-battery result remains labelled
**parent stack**. Nothing here is extrapolated, and no number is carried over
from a Commercial run.

## What is being measured, and what is not

This is a Community release record. It does not carry Commercial results, and
it does not publish evidence artefacts. The functional workbook
(`docs/qa/AI_Asset_Hub_Functional_Test_Cases*.xlsx`), the harness result JSON,
the JUnit XML and the contract-validation report are all produced by the
commands below and are all deliberately excluded from Git by `.gitignore`. If
you want the artefacts, generate them; do not take a committed copy on trust,
because a committed copy cannot be distinguished from a hand-edited one.
The same policy applies to `backend/coverage-unit.json`,
`backend/coverage-integration.json` and `backend/coverage-combined.json`.
The tracked `backend/.coveragerc` is part of the measurement contract because
its greenlet tracing is required to attribute nested route-factory handlers.

## Commands that produced these numbers

```sh
# selection floor and unit suite
python scripts/assert_pytest_unit_count.py
cd backend && python -m pytest tests/unit -m "not load and not integration" -q

# combined unit + integration coverage, with the tier gate
./scripts/run_combined_coverage.sh gate

# frontend
cd frontend && npm ci && npx tsc --noEmit && npm run lint && npm run test

# two fresh-stack Community batteries, Playwright evidence, seed 42 shuffle,
# result-map comparison, evidence validation and custody verification
bash scripts/run_community_determinism.sh
```

`.github/workflows/ci.yml` separates `tests`, `determinism`, `ui` and `docker`.
It runs for pull requests and pushes to `main`, and each job uploads its own
evidence even when another job fails. This workflow has been replayed locally;
it has not yet run on a hosted GitHub runner.

## CI shape and measured minutes

The previous single `verify` job had a 45-minute timeout. Replaying its
components on the final tree with warm dependency and image caches took
**14.0 runner-minutes**: 247.5 s for backend gates, 48.8 s for frontend static
and Jest checks, 38.6 s for the shipping frontend build, and 506 s for one
functional battery.

The four independent jobs have configured timeouts totalling 155 minutes. Their
local measured sum is **28.9 runner-minutes**: `tests` 4.1, `determinism` 17.0,
`ui` 7.3 and `docker` 0.5. On parallel runners the measured critical path is
17.0 minutes. The additional 14.9 billed minutes buy an independent browser
job, a second fresh-stack battery, a status-map comparison, and tests plus a
seeded demo inside the built images.

These are local warm-cache measurements, not hosted-runner billing data. The
browser download step is excluded because the local matching browser was
already installed; a separate download attempt hit a transient `ECONNRESET`.

## Headline numbers

- **Unit selection: 417 tests selected of 421 collected**, four deselected by
  the `not load and not integration` marker filter. The recorded floor is
  **417**, exact by design, not a coverage-style margin. Measured 31 August 2026.
  *(Community, this repository)*
- **Combined line coverage 80.52 per cent, combined branch coverage 60.10 per
  cent**, against Community Tier B ratchet floors of 79 and 59. In absolute
  terms that is 5,513 of 6,847 statements and 922 of 1,534 branches.
  *(generated coverage artefact, measured 31 August 2026)*
- **Split coverage: unit line 61.27 per cent, integration line 74.97 per cent,
  combined line 80.52 per cent**, against split ratchet floors of 59, 73 and
  79. Unit branch coverage is 28.81 per cent and integration branch coverage
  48.11 per cent; the combined figure is higher than either because the two
  runs cover different paths. *(generated coverage artefacts, measured
  31 August 2026)*
- **Frontend: 31 suites and 145 tests passed**, 23.2 s for Jest under Node
  20.20.2. *(Community, this repository, re-run on the measurement date)*
- **API surface: 296 documented operations**, of which **89 are Commercial
  route stubs that answer HTTP 403** and **207 are Community operations**.
  Counted from the application's own OpenAPI document with
  `EDITION=community`, cross-checked against `COMMERCIAL_ROUTE_MANIFEST`.
  *(Community, this repository)* Since then the filesystem storage backend
  added two Community operations (`GET` and `PUT
  /api/v1/storage/filesystem/object`), making **298** and **209**, as
  `docs/API-REFERENCE.md` records; the other figures on this page were not
  re-measured for that change.
- **Functional catalogue: 385 unique cases**, no duplicate identifiers, no
  route claimed that the OpenAPI document does not expose, and no invented
  field names. *(Community, this repository)*
- **Community functional profile: 314 Pass, 71 Not Applicable.** Zero Fail,
  zero Skipped, zero Not Run, zero Blocked, zero Error. *(Community profile of
  a shared catalogue)*
- **Community determinism: two fresh-stack batteries produced identical
  385-case status maps.** The baseline took 506 s, the seed-42 shuffled pass
  took 510 s, and the order assertion reported zero mismatches. Both result
  workbooks passed the automation-label invariant with no violations.
  *(Community, this repository)*
- **Custody: a checksum signed inside the shipping API image, then verified
  using only `/.well-known/hub-keys`**, with no server-local key material
  available to the verifier. *(Community, this repository)*
- **Order independence: four full batteries, all 385 Pass, zero status
  mismatches.** *(parent stack)*

## Per-module coverage floors that are actually enforced

Tier A names modules where a regression matters more than the average, and
holds each one to its own floor rather than to the repository mean. Every
floor is a regression ratchet set one or two whole points below the measured
result, not a target anybody aspired to. Measured values on the release run,
with the enforced floor in brackets:

| module | line | branch | statements | uncovered |
|---|---:|---:|---:|---:|
| `backend/app/core/tenancy.py` | 100.0% (98) | 100.0% (98) | 40 | 0 |
| `backend/app/core/governance_retention.py` | 100.0% (98) | 100.0% (98) | 7 | 0 |
| `backend/app/core/url_guard.py` | 98.1% (97) | 95.8% (94) | 107 | 2 |
| `backend/app/core/startup_checks.py` | 92.8% (91) | 87.9% (86) | 152 | 11 |
| `backend/app/core/content_service.py` | 91.5% (90) | 78.6% (77) | 366 | 31 |
| `backend/app/api/_asset_router.py` | 81.6% (80) | 72.7% (71) | 532 | 98 |
| `backend/app/core/rate_limit.py` | 81.2% (80) | 63.9% (62) | 149 | 28 |

Read the last two rows honestly. `backend/app/api/_asset_router.py` is the shared factory
behind all seven asset families and it is the largest single module in the
backend; 98 uncovered statements there is the biggest untested surface in the
Community edition. `backend/app/core/rate_limit.py` at 63.9 per cent branch coverage is the
weakest branch figure among the named modules, and rate limiting is exactly
the sort of code whose rare branches are the interesting ones. Both clear
their floors, but only because the floors were set beneath them.

All three final coverage reports count the same 6,847 statements.

## Current Community determinism and the historical four batteries

A functional harness that only passes in catalogue order is not evidence of
anything; it is evidence that case *n* quietly depends on case *n-1*. So the
harness was measured for order independence rather than assumed to have it.

On 28 August 2026, `scripts/run_community_determinism.sh` ran two independent
Community batteries on fresh test-stack volumes. Each battery ran Playwright,
then the complete Community profile. The first used catalogue order. The
second used shuffle seed **42**. Both returned 314 Pass and 71 Not Applicable,
and `scripts/assert_harness_order_independence.py` reported:

```text
ORDER DEPENDENCE: 0 mismatches across 385 cases
ORDER DEPENDENCE: no disagreements in this pair
```

That pair is now the dedicated `determinism` CI job. The older four-battery
measurement below remains useful historical evidence, but it came from the
parent stack rather than this Community repository.

Four full batteries were run over unchanged code. Three used catalogue order.
The fourth shuffled both edition passes with a recorded seed, `202608223`.
Every one of the four was additionally compared against a fresh-stack pass
shuffled with seed **42**, using `scripts/assert_harness_order_independence.py`,
which compares status only and exits 1 on any disagreement.

| battery | order | cross-check | merged statuses |
|---|---|---|---:|
| 1 | catalogue | shuffle seed 42 | 385 Pass |
| 2 | catalogue | shuffle seed 42 | 385 Pass |
| 3 | catalogue | shuffle seed 42 | 385 Pass |
| 4 | shuffled, seed 202608223 | shuffle seed 42 | 385 Pass |

Zero status mismatches in every pair, and the SHA-256 of the status map
carried the same prefix `584c93d077d30d86` on all four.

Two things must be said plainly about this table. First, it is a **parent
stack** measurement: those batteries merged a Community pass and an Enterprise
pass, which is why the total is 385 Pass rather than the 314 Pass and 71 Not
Applicable that Community alone produces. Second, order independence was
*achieved*, not discovered. Earlier batteries in July 2026 disagreed on 19 and
then 37 cases, and raw failure counts swung from 10 to 50 on identical code.
Those disagreements were fixed at the mechanism level, by making each case
create the fixtures it needs, and never by pinning execution order or
declaring a predecessor. Reproduce the current Community check with:

```sh
bash scripts/run_community_determinism.sh
```

## The five public gates, and what each one says when it refuses

A gate nobody has seen fail is a gate nobody knows works. Each message below
was produced by deliberately breaking the input on the measurement date. None
of these are hypothetical wording.

**1. Unit selection floor.** `scripts/assert_pytest_unit_count.py` collects the
unit suite and refuses if it has shrunk, so coverage percentages cannot be
improved by deleting tests.

```text
Unit suite collected 405 tests (floor 402; marker filter deselects load/integration)
ERROR: unit suite shrank: collected 405 < floor 100000
```

*(The floor was raised to an impossible value for the negative control. The
first line is the passing output from an earlier measurement whose floor was
402. The recorded floor on 31 August 2026 is 417.)*

**2. Coverage tiers.** `./scripts/run_combined_coverage.sh gate` runs
`scripts/check_coverage_tiers.py --enforce`, which enforces the Tier B
combined floors and every Tier A module floor.

```text
Tier B (unset) → strictest: combined line 80.36% < floor 99% (branch was 60.12%, floor 99%)
Tier B (unset) → strictest: combined branch 60.12% < floor 99% (line was 80.36%, floor 99%)
```

*(Floors were raised to 99 for the negative control; the real Community floors
are 79 and 59. `EDITION` was unset for that run, which is why the label reads
"strictest": an unset or unrecognised edition takes the tightest floor on each
metric rather than a lenient default. Note that the refusal prints both
dimensions, so a reader can see whether one or both moved.)*

**3. Functional release assertion.** `scripts/assert_functional_release_results.py`
compares the harness output against the generated catalogue for the requested
edition profile. It refuses on a missing case, an extra case, or any status
the profile does not allow.

```text
OK: community harness 385/385 complete; Not Applicable=71, Pass=314
ERROR: community harness has 1 unexpected result(s): ANL-001=Fail, expected Pass
```

*(A single Pass was flipped to Fail in a copy of the results file. The gate is
not satisfied by a summary count; it checks each case identifier.)*

**4. Published custody keys.** `scripts/assert_hub_keys.py` refuses a key
document that is not really a key document, and refuses a development key in a
context that expects a configured one.

```text
hub-keys assertion passed: kid=hub-local-proof-2026, keys=1, content_type=application/json
hub-keys assertion failed: response is HTML, not a Hub key document
hub-keys assertion failed: generated development kid is forbidden: hub-dev-abc123
hub-keys assertion failed: configured kid 'hub-prod-2026' not published; got ['hub-local-proof-2026']
```

The HTML case is the one that matters in practice: a misconfigured proxy that
serves the frontend's 404 page at `/.well-known/hub-keys` would otherwise look
like a working key endpoint to a naive `curl`. The gate also refuses redirects
and any status other than 200.

**5. Custody receipt verification.** `examples/verify_custody.py` fetches the
published key document, selects the key named by the receipt, and verifies the
Ed25519 signature over `sha256:<checksum>`. It has no other input, so it
cannot be satisfied by trusting the server.

```text
Custody receipt verified
cryptography.exceptions.InvalidSignature
```

*(The second line is the whole outcome when one hex character of the checksum
is changed. The script exits 1. It is a raw exception rather than a friendly
message, which is noted below as a rough edge.)*

## Custody proof, in full

The claim is narrow and worth stating exactly. When the Hub takes custody of
content, it computes a SHA-256 over the stored bytes and signs the ASCII
string `sha256:<hex>` with an Ed25519 private key that never leaves the API
container. It publishes the matching public key at `/.well-known/hub-keys`,
unauthenticated, with `Access-Control-Allow-Origin: *`.

On the measurement date, in the Community test stack:

1. `examples/create_custody_receipt.py` logged in as the stack admin, created a
   module, created version `1.0.0`, uploaded a small file, and wrote out the
   three receipt fields: `checksum_sha256`, `signature_b64` and
   `signing_key_id`. The checksum is computed by the Hub over the bytes it
   stored.
2. `scripts/sign_custody_receipt_in_stack.py` signed that checksum with
   `app.core.custody.sign_checksum` **inside the running API container**, so
   the private key never crossed the container boundary.
3. `scripts/assert_hub_keys.py` confirmed the published document was JSON, was
   not a redirect, contained a non-empty key list, carried no generated
   development key identifier, and published the configured
   `hub-aihub-test-2026`.
4. `examples/verify_custody.py` re-fetched the key document over HTTP, matched
   the receipt's `signing_key_id` to a published key, and verified the
   signature. It printed `Custody receipt verified`.

Step four is the point. The verifier holds no server-local key material, no
database access and no session. Everything it needs is the three-field receipt
and a public URL. That is what makes the receipt portable evidence rather than
a claim the server makes about itself.

Step two also has to be stated plainly rather than glossed. In this release,
signing is automatic only on the URI-ingest custody path, where
`backend/app/workers/retrieval.py` calls `sign_checksum` after it has pulled and
hashed the bytes. A direct multipart upload stores a checksum but does not
sign it by itself, which is why the release evidence uses an explicit signing
step. A publisher can also attach an externally produced signature to a module
version through the supply-chain patch route. Automatic signing on every
custody upload is a gap, not a feature.

The signing key identifier in that stack is a deterministic test fixture
(`HUB_SIGNING_KID=aihub-test-2026`, becoming `hub-aihub-test-2026`) declared in
`docker-compose.test.yml`. It is not a production credential and it is not
secret. A deployment that sets no `HUB_SIGNING_*` values generates a key on
first boot and publishes it under a `hub-dev-` identifier, which
`scripts/assert_hub_keys.py` deliberately refuses; see `docs/QUICKSTART.md`.

## Limitations, stated before someone else finds them

The release discipline is that a clean green result invites more
scepticism than a messy one, so here is what these numbers do not say.

- **80.52 per cent combined line coverage is not 80 per cent of behaviour
  tested.** Coverage counts statements executed, not assertions made. A line
  executed by a test that asserts nothing about it counts the same as one
  under a precise assertion. The branch figure, 60.10 per cent, is the more
  honest reading, and it is the lower one.
- **Every floor in this repository is a ratchet, not a standard.** Tier A, Tier
  B and the split floors were all set one or two whole points below what was
  measured on 28 August 2026. They catch regression; they do not assert that
  the current level is good enough. `backend/app/core/rate_limit.py` at 63.9 per cent branch and
  `backend/app/api/_asset_router.py` at 72.7 per cent branch pass for exactly that reason.
- **314 Pass is not 385 Pass.** Seventy-one cases are Not Applicable in
  Community because they exercise Commercial capability. Recording them as Not
  Applicable rather than dropping them is deliberate: the count of what this
  edition does not do stays visible. But nobody should read 314 Pass as
  coverage of the whole catalogue.
- **The four historical batteries are parent-stack evidence.** This repository
  now has a clean two-battery Community comparison, not four Community
  batteries. The older table remains labelled so the two scopes cannot be
  mistaken for each other.
- **Playwright is environment-sensitive.** The two determinism batteries each
  recorded 62 passed and 11 edition or visual skips under Node 20.20.2. A
  separate UI replay without the mail profile recorded 61 passed and 12 skips.
  A transient browser-download attempt failed with `ECONNRESET`; the suites
  themselves passed using the already installed matching browser.
- **The 17 automation-label violations are fixed at evidence production.**
  Enterprise Playwright cases that are Not Applicable in Community now retain
  their real `frontend/e2e/<spec>.spec.ts::<title>` ownership citation. The
  validator was not weakened: both fresh result workbooks report `(no
  violations)`.
- **`examples/verify_custody.py` fails with a bare traceback.** An
  `InvalidSignature` exception is correct behaviour and the exit code is right,
  but the operator experience is poor. It is a known rough edge.
- **A single measurement is not a distribution.** The coverage figures come
  from one combined run on one machine. The functional harness has been shown
  to be order-independent; it has not been shown to be immune to a slow
  network or a loaded CI agent.

## Not yet verified

As of this report, the four-job workflow in `.github/workflows/ci.yml` has
**not been recorded as run on a hosted GitHub runner**. It was replayed locally
on macOS with Docker Desktop. The first hosted pull-request run is still to
come.

The actual runtime evidence is limited to **CPython 3.12.8** and **Node.js
20.20.2** on the host. The shipping containers reported **CPython 3.12.14**
and **Node.js 20.20.2**. No other Python or Node major is supported or claimed.

Clean-clone verification has been performed twice, on 31 August 2026 against
commit `43b1407`, from new clones with no `.env` file, no virtual environment,
no `node_modules` and no project images; both runs are recorded in
`docs/qa/OSS-CLEAN-CLONE-VERIFICATION.md`. Both ran on the same host, so
verification on a second, separate machine has not been done, and the host
already held the two pinned verification libraries. Production deployment,
Commercial behaviour, mail, single sign-on and custom signing keys were outside
that walkthrough.

There is no `doctor` command. Troubleshooting remains a documented sequence of
Compose, health, configuration and log checks in
`docs/TROUBLESHOOTING.md`.

## What would make this report stronger

A hosted pull-request run, a clean-clone run on a machine other than the one
already used, lifting `backend/app/core/rate_limit.py` branch coverage away from
its floor, and giving `examples/verify_custody.py` a human-readable refusal
would make this report stronger. Those are the next honest improvements, in
that order.
