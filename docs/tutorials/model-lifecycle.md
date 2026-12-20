# A model's life through the Hub

In this tutorial you follow one model from registration to retirement of its
first version, the way a team would in practice. You will:

- register the training dataset and record where it lives;
- register a model, add version 1.0.0 and upload its weights;
- record lineage from the dataset to the model;
- attach an evaluation report as evidence;
- verify the weights and sign a custody receipt;
- promote 1.0.0 to `published` and see what that freezes;
- release 1.1.0 and deprecate 1.0.0;
- read the audit trail;
- export a bundle that someone outside the Hub can check.

You drive the Hub from Python with the SDK (the `ai_asset_hub` package in
`sdk/python`, version 0.6.0). Where the SDK has no method for a step (version
metadata, lineage and audit), you call the REST API with `httpx`, which
the SDK already depends on.

Allow about thirty minutes.

**Note.** Every code block below was traced against the API routers and the SDK
source in this repository. The printed output is illustrative: identifiers,
checksums and timestamps differ on every run, and some fields are left out.

## Contents

- [Before you start](#before-you-start)
- [1. Set up a Python environment](#1-set-up-a-python-environment)
- [2. Register the training dataset](#2-register-the-training-dataset)
- [3. Register the model and upload its weights](#3-register-the-model-and-upload-its-weights)
- [4. Record lineage](#4-record-lineage)
- [5. Attach evidence](#5-attach-evidence)
- [6. Verify the weights and sign a receipt](#6-verify-the-weights-and-sign-a-receipt)
- [7. Promote version 1.0.0](#7-promote-version-100)
- [8. Release 1.1.0 and deprecate 1.0.0](#8-release-110-and-deprecate-100)
- [9. Read the audit trail](#9-read-the-audit-trail)
- [10. Export a bundle someone else can check](#10-export-a-bundle-someone-else-can-check)
- [What you did](#what-you-did)
- [Clean up](#clean-up)
- [Where next](#where-next)

## Before you start

- Finish [Getting started](../QUICKSTART.md) first, or at least its first
  section, so that a development Hub answers on `http://localhost:9001`.
- You need Python 3.12 on the host and a terminal open at the repository root.
- This tutorial signs in as the bootstrap administrator. In Community only an
  admin can read the audit log, so the whole tutorial runs as admin. The
  [roles reference](../reference/roles-and-permissions.md) says which steps an
  `editor` could do.

## 1. Set up a Python environment

Create a virtual environment outside the repository, install the SDK from this
checkout, and add `cryptography` for the receipt verifier:

```sh
python3 -m venv /tmp/aihub-tutorial-venv
/tmp/aihub-tutorial-venv/bin/pip install -e sdk/python "cryptography==46.0.7"
mkdir -p /tmp/aihub-tutorial
```

Start an interactive session with that interpreter. Paste each Python block
below into the same session, in order.

```sh
AHUB_ADMIN_PASSWORD=admin-change-me /tmp/aihub-tutorial-venv/bin/python
```

Sign in. `Client.login` stores the bearer token inside the client; you also
keep the token for the few calls you make with `httpx` directly.

```python
import hashlib, json, os, pathlib
import httpx
from ai_asset_hub import Client

HUB = "http://localhost:9001"
WORK = pathlib.Path("/tmp/aihub-tutorial")

client = Client(base_url=HUB)
token = client.login("admin@localhost", os.environ["AHUB_ADMIN_PASSWORD"])["access_token"]
api = httpx.Client(
    base_url=f"{HUB}/api/v1",
    headers={"Authorization": f"Bearer {token}"},
    timeout=30,
)
print(client.list_models(limit=5)["total"], "models in the catalogue")
```

```text
3 models in the catalogue
```

That count is the demo seed. If you set `SEED_DEMO=false` on a fresh volume, it
is 0.

## 2. Register the training dataset

An **asset** is a stable identity; a **version** is a fact about it at a point
in time. Create the dataset and one version:

```python
dataset = client.create_dataset(
    "support-tickets",
    description="Labelled support tickets used to train the ticket router",
    owner="ml-platform",
    tags=["tutorial", "support"],
)
ds_v = client.create_dataset_version(dataset["id"], "2026-10", format="parquet")
print(dataset["id"], ds_v["version"], ds_v["lifecycle_status"])
```

```text
5b0c…  2026-10  draft
```

The data itself stays in your own bucket. Record it as an external URI and ask
for `reference` custody, so the Hub stores the pointer and does not try to
fetch it. The SDK has no dataset content method, so this call goes straight to
the API:

```python
r = api.post(
    f"/datasets/{dataset['id']}/versions/{ds_v['id']}/content/external-uri",
    json={"uri": "s3://example-bucket/support-tickets/2026-10/", "custody_mode": "reference"},
)
r.raise_for_status()
print(r.json()["content_kind"], r.json()["external_uri"])
```

```text
external_uri s3://example-bucket/support-tickets/2026-10/
```

The Hub now says honestly what it holds: a pointer, not the bytes. Under the
default `tiered` custody mode a dataset would normally be taken into custody,
but the Hub's retrieval worker only fetches `http` and `https`, so an `s3://`
URI would stay a pointer anyway. See
[Custody and receipts](../explanation/custody-and-receipts.md).

## 3. Register the model and upload its weights

```python
model = client.create_model(
    "ticket-router",
    description="Routes inbound support tickets to a queue",
    owner="ml-platform",
    license="apache-2.0",
    tags=["tutorial", "support"],
)
v1 = client.create_model_version(model["id"], "1.0.0", framework="pytorch", task="classification")
print(model["id"], v1["version"], v1["content_kind"])
```

```text
9e41…  1.0.0  none
```

Make a stand-in weights file and upload it. The Hub streams the bytes into
object storage and computes a SHA-256 over what it stored:

```python
weights = WORK / "ticket-router-1.0.0.bin"
weights.write_bytes(b"ticket-router weights, version 1.0.0\n")
local_sha = hashlib.sha256(weights.read_bytes()).hexdigest()

uploaded = client.upload_model_content(model["id"], v1["id"], weights)
print(uploaded["content_kind"], uploaded["file_size"])
print("checksums match:", uploaded["checksum_sha256"] == local_sha)
```

```text
uploaded 37
checksums match: True
```

If they did not match, the Hub would have stored something other than what you
sent, which is exactly what this field exists to expose.

## 4. Record lineage

A **lineage edge** says how two assets relate. Record that the model was
trained on the dataset. All five fields are required; `relation` is free text
of up to 64 characters.

```python
edge = api.post("/lineage/edges", json={
    "from_asset_type": "dataset", "from_asset_id": dataset["id"],
    "to_asset_type": "model", "to_asset_id": model["id"],
    "relation": "trained_on",
})
edge.raise_for_status()

neighbours = api.get("/lineage/neighbors", params={"asset_type": "model", "asset_id": model["id"]}).json()
print([(e["relation"], e["from_asset_type"]) for e in neighbours["parents"]])
```

```text
[('trained_on', 'dataset')]
```

Community answers one hop at a time. The whole-graph query is Commercial and
answers HTTP 403.

## 5. Attach evidence

Evidence is anything you will later need to show: here, an evaluation report.
Store it as an artefact with its own version and checksum, and link it to the
model:

```python
report = WORK / "ticket-router-1.0.0-eval.json"
report.write_text(json.dumps({"dataset_version": "2026-10", "accuracy": 0.91, "macro_f1": 0.88}))

evidence = client.create_artifact(
    "ticket-router-1.0.0-eval",
    description="Evaluation report for ticket-router 1.0.0",
    owner="ml-platform",
    type="evaluation-report",
    tags=["tutorial", "evidence"],
)
ev_v = client.create_artifact_version(evidence["id"], "1.0.0")
client.upload_artifact_content(evidence["id"], ev_v["id"], report)

api.post("/lineage/edges", json={
    "from_asset_type": "model", "from_asset_id": model["id"],
    "to_asset_type": "artifact", "to_asset_id": evidence["id"],
    "relation": "evaluated_by",
}).raise_for_status()
```

Put the headline numbers on the model version as well, so they travel with it.
Version metadata has no SDK method; use `PATCH` on the version:

```python
api.patch(
    f"/models/{model['id']}/versions/{v1['id']}",
    json={"metadata": {"evaluation_artifact_id": evidence["id"], "accuracy": 0.91, "macro_f1": 0.88}},
).raise_for_status()
```

The accuracy figures here are invented for the tutorial; the Hub records what
you give it and does not check it.

## 6. Verify the weights and sign a receipt

Verification re-reads the stored object and recomputes the digest rather than
trusting the database:

```python
result = client.verify_model_content(model["id"], v1["id"])
print(result["ok"], result["checksum_match"])
```

```text
True True
```

A **custody receipt** goes further: it is the Hub's Ed25519 signature over the
string `sha256:<hex>`, which anyone can check against the public key at
`/.well-known/hub-keys`. In this release the Hub signs automatically only when
it fetches content from an `http` or `https` URI itself. For a direct upload,
like this one, you sign explicitly. Save the unsigned receipt first:

```python
(WORK / "receipt-unsigned.json").write_text(json.dumps({
    "checksum_sha256": uploaded["checksum_sha256"],
    "signature_b64": None,
    "signing_key_id": None,
}))
```

Then, in a second terminal at the repository root, sign it with the key inside
the API container, and verify it with nothing but the receipt and the public
URL:

```sh
docker compose exec -T api python -c "
import json, sys
from app.core.custody import sign_checksum
receipt = json.load(sys.stdin)
receipt['signature_b64'], receipt['signing_key_id'] = sign_checksum(receipt['checksum_sha256'])
print(json.dumps(receipt, indent=2))
" < /tmp/aihub-tutorial/receipt-unsigned.json > /tmp/aihub-tutorial/receipt.json

/tmp/aihub-tutorial-venv/bin/python examples/verify_custody.py \
  /tmp/aihub-tutorial/receipt.json --hub-url http://localhost:9001
```

```text
Custody receipt verified
```

On this development stack the key identifier starts `hub-dev-`, and the key
disappears when the API container is recreated. That is why
[Sign and verify custody receipts](../how-to/sign-and-verify-custody-receipts.md)
matters before anyone relies on a receipt.

## 7. Promote version 1.0.0

Versions move through a small state machine:

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> published
    published --> deprecated
    deprecated --> published
    deprecated --> retired
    retired --> [*]
```

Back in Python, publish 1.0.0:

```python
v1 = client.set_model_version_lifecycle(model["id"], v1["id"], "published")
print(v1["lifecycle_status"])
```

```text
published
```

Publishing freezes the version. Only `changelog` and `metadata` may still
change; anything else is refused with a problem code:

```python
r = api.patch(f"/models/{model['id']}/versions/{v1['id']}", json={"framework": "onnx"})
print(r.status_code, r.json()["detail"]["code"])
```

```text
409 version.immutable_after_publish
```

**Note.** Pass lifecycle states exactly as the API names them: `published`,
`deprecated`, `retired` (`draft` is only the starting state). The SDK forwards
the string unchanged, and `ahub … version-lifecycle --status` accepts the same
three targets.

## 8. Release 1.1.0 and deprecate 1.0.0

```python
weights_v2 = WORK / "ticket-router-1.1.0.bin"
weights_v2.write_bytes(b"ticket-router weights, version 1.1.0\n")

v2 = client.create_model_version(model["id"], "1.1.0", framework="pytorch", task="classification",
                                 changelog="Retrained on 2026-10 tickets with rebalanced queues")
client.upload_model_content(model["id"], v2["id"], weights_v2)
client.set_model_version_lifecycle(model["id"], v2["id"], "published")
client.set_model_version_lifecycle(model["id"], v1["id"], "deprecated")

for v in client.list_model_versions(model["id"])["items"]:
    print(v["version"], v["lifecycle_status"])
```

```text
1.1.0 published
1.0.0 deprecated
```

`deprecated` is not the end: it can return to `published`, or move on to
`retired`, which is terminal. A version that has ever left `draft` cannot be
deleted; `DELETE` on it returns `409 version.not_draft`.

## 9. Read the audit trail

Every step above wrote an audit event in the same transaction as the change.
Read them back and keep the ones about this model:

```python
events = api.get("/audit/events", params={"resource_type": "model", "limit": 200}).json()
for e in reversed([e for e in events if e["resource_id"] == model["id"]]):
    print(e["created_at"][:19], e["action"], e["details"])
```

```text
2026-10-20T10:01:12 model.create {'name': 'ticket-router'}
2026-10-20T10:01:12 model.version.create {…}
2026-10-20T10:01:13 model.content.upload {'version_id': '…'}
2026-10-20T10:01:20 model.version.update {'version_id': '…', 'fields': ['metadata']}
2026-10-20T10:01:24 model.version.lifecycle {'version_id': '…', 'from': 'draft', 'to': 'published'}
…
```

The verification in step 6 is recorded too, as a `content.verify` event. The
lineage edges are recorded under `resource_type=lineage_edge`. The full list of
action names is in [Audit events](../reference/audit-events.md).

## 10. Export a bundle someone else can check

Community has no compliance-pack export (that is Commercial), but everything a
reviewer needs is readable through the API. Write the records, the receipt and
the weights to one folder:

```python
bundle = WORK / "ticket-router-export"
bundle.mkdir(exist_ok=True)

(bundle / "model.json").write_text(json.dumps(client.get_model(model["id"]), indent=2))
(bundle / "dataset.json").write_text(json.dumps(client.get_dataset(dataset["id"]), indent=2))
(bundle / "lineage.json").write_text(json.dumps(
    api.get("/lineage/neighbors", params={"asset_type": "model", "asset_id": model["id"]}).json(), indent=2))
(bundle / "audit.json").write_text(json.dumps(
    [e for e in events if e["resource_id"] == model["id"]], indent=2))
(bundle / "receipt-1.0.0.json").write_text((WORK / "receipt.json").read_text())

copy = client.download_model_content(model["id"], v1["id"], bundle / "ticket-router-1.0.0.bin")
print(hashlib.sha256(copy.read_bytes()).hexdigest() == local_sha)
print(sorted(p.name for p in bundle.iterdir()))
```

```text
True
['audit.json', 'dataset.json', 'lineage.json', 'model.json', 'receipt-1.0.0.json', 'ticket-router-1.0.0.bin']
```

`download_model_content` streams the bytes through the Hub's
`GET …/content/download` route and returns the path it wrote.

A reviewer with the bundle and network access to your Hub's public keys can now
check, without an account:

```sh
shasum -a 256 /tmp/aihub-tutorial/ticket-router-export/ticket-router-1.0.0.bin
/tmp/aihub-tutorial-venv/bin/python examples/verify_custody.py \
  /tmp/aihub-tutorial/ticket-router-export/receipt-1.0.0.json --hub-url http://localhost:9001
```

The first digest must equal `checksum_sha256` in the receipt, and the second
command must print `Custody receipt verified`.

## What you did

You registered a dataset by reference and a model by custody, linked them with
lineage, attached an evaluation artefact as evidence, verified and signed the
weights, promoted one version and deprecated it in favour of the next, read the
audit trail, and exported a bundle a third party can verify.

## Clean up

The assets stay in the catalogue. To remove them, archive and then purge each
one (purge is permanent and admin-only):

```python
for kind, asset in (("model", model), ("dataset", dataset), ("artifact", evidence)):
    getattr(client, f"archive_{kind}")(asset["id"])
    getattr(client, f"purge_{kind}")(asset["id"])
```

To discard the whole development catalogue instead, run `docker compose down -v`
at the repository root. That deletes the Postgres and object-store volumes.

## Where next

- [Use the Python SDK and CLI](../how-to/use-the-python-sdk.md) for everyday SDK
  use, and the [SDK reference](../reference/python-sdk.md) for every method.
- [Gate your CI/CD pipeline on provenance](../CONSUMER-CI.md) to make a
  deployment depend on a receipt.
- [The user guide](../USER-GUIDE.md) for the concepts behind each step.
