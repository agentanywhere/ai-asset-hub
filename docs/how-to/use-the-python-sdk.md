# Use the Python SDK and CLI

**Goal:** install the `ai_asset_hub` Python package and its `ahub` command,
point them at a Hub, and do the everyday catalogue work from code or a shell.

**Prerequisites:** Python 3.12 (the package declares `>=3.12,<3.13`), a
running Hub, and either an API key or an account. The package is not on PyPI;
you install it from this repository.

## Contents

- [1. Install](#1-install)
- [2. Choose how to authenticate](#2-choose-how-to-authenticate)
- [3. Do the common tasks](#3-do-the-common-tasks)
- [4. Call the API for what the SDK does not wrap](#4-call-the-api-for-what-the-sdk-does-not-wrap)
- [Check that it worked](#check-that-it-worked)
- [If it did not work](#if-it-did-not-work)
- [Related](#related)

## 1. Install

From a checkout, into a virtual environment:

```sh
python3 -m venv .venv
.venv/bin/pip install -e sdk/python
```

Or straight from the repository:

```sh
pip install "git+https://github.com/agentanywhere/ai-asset-hub.git#subdirectory=sdk/python"
```

Add `[completion]` (`pip install -e "sdk/python[completion]"`) for shell tab
completion through `argcomplete`.

## 2. Choose how to authenticate

The client sends `X-API-Key` when it has a key, otherwise a bearer token from
`login()`.

```python
from ai_asset_hub import Client

client = Client(base_url="http://localhost:9001", api_key="ahub_...")
```

```python
from ai_asset_hub import Client

client = Client(base_url="http://localhost:9001")
client.login("admin@localhost", "admin-change-me")
```

In Community only an admin can mint API keys, and a key acts with that admin's
rights; see [Configure authentication](configure-authentication.md#4-mint-list-and-revoke-api-keys).

For the CLI, set the environment, or write a profile file at
`~/.ahub/config.toml`:

```sh
export AHUB_BASE_URL=http://localhost:9001
export AHUB_API_KEY=ahub_...
```

```toml
[default]
base_url = "http://localhost:9001"
api_key  = "ahub_..."

[production]
base_url = "https://hub.example.com"
api_key  = "ahub_..."
```

Precedence, highest first: `--base-url` and `--api-key` flags, then
`AHUB_BASE_URL` and `AHUB_API_KEY`, then the profile (`--profile`, default
`default`), then `http://localhost:9001`. `ahub --login …` prompts for an email
and password when no key is set.

## 3. Do the common tasks

Register a model, add a version, upload and verify its weights:

```python
model = client.create_model("fraud-scorer", owner="risk", tags=["production"])
version = client.create_model_version(model["id"], "1.0.0", framework="pytorch", task="classification")
client.upload_model_content(model["id"], version["id"], "./model.pt")
print(client.verify_model_content(model["id"], version["id"])["checksum_match"])
client.set_model_version_lifecycle(model["id"], version["id"], "published")
```

List and page:

```python
page = client.list_models(q="fraud", limit=10)
print(page["total"], [m["name"] for m in page["items"]])

for item in client.iter_models(tag="production"):
    print(item["id"], item["name"])
```

Search across every family:

```python
for hit in client.search(q="fraud", asset_type="model"):
    print(hit)
```

The same from a shell:

```sh
ahub --output json model create --name fraud-scorer --owner risk --tags production
ahub model version-create MODEL_ID --version 1.0.0 --framework pytorch
ahub model content-upload MODEL_ID VERSION_ID --file ./model.pt
ahub model content-verify MODEL_ID VERSION_ID
ahub search -q fraud --type model
```

`--output` is `table` (default), `json` or `yaml`.

## 4. Call the API for what the SDK does not wrap

Download content and move lifecycles with the SDK or the CLI:

```python
client.download_model_content(model["id"], version["id"], dest="./model-copy.pt")
client.set_model_version_lifecycle(model["id"], version["id"], "deprecated")
```

```sh
ahub model content-download MODEL_ID VERSION_ID --dest ./model-copy.pt
ahub model version-lifecycle MODEL_ID VERSION_ID --status deprecated
```

Downloads stream through the Hub's `GET …/content/download` route, so they work
even when the object store is not reachable from your machine. Lifecycle
targets are `published`, `deprecated` and `retired`.

The SDK has no methods for version `PATCH`, lineage, audit, the edition
endpoint, users, API keys, or the non-upload content kinds (external URI,
endpoint, inline, artefact reference); the full list is in the
[SDK reference](../reference/python-sdk.md#what-the-sdk-does-not-cover). Call
the API directly; `httpx` is already installed with the SDK:

```python
import httpx

token = client.login("admin@localhost", "admin-change-me")["access_token"]
api = httpx.Client(base_url="http://localhost:9001/api/v1",
                   headers={"Authorization": f"Bearer {token}"}, timeout=30)
api.post("/lineage/edges", json={
    "from_asset_type": "dataset", "from_asset_id": "…",
    "to_asset_type": "model", "to_asset_id": model["id"],
    "relation": "trained_on",
}).raise_for_status()
```

## Check that it worked

```sh
ahub --output json model list --limit 1
```

prints a JSON object with `items`, `total`, `skip` and `limit`. In Python,
`client.list_models(limit=1)["total"]` returns an integer.

## If it did not work

| what you see | cause and fix |
|---|---|
| `AuthError: Authentication failed (HTTP 401)` | no key, a revoked key, or a key without the `ahub_` prefix; check `AHUB_API_KEY` |
| `httpx.HTTPStatusError` with 403 | your role does not allow the call, or it is a Commercial operation |
| `httpx.HTTPStatusError` with 404 `content.not_uploaded` on a download | the version has no uploaded bytes (for example, it holds an external URI) |
| a call hangs for several seconds, then fails | the client retries 429 and 5xx responses up to three times with back-off; see [Retry behaviour](../reference/python-sdk.md#retry-behaviour) |
| `pip` refuses to install | the package requires Python 3.12 exactly |

## Related

- [A model's life through the Hub](../tutorials/model-lifecycle.md), a full
  SDK walkthrough
- [Python SDK reference](../reference/python-sdk.md)
- [Gate your CI/CD pipeline on provenance](../CONSUMER-CI.md) and the recipes in
  `examples/ci-cd/`
