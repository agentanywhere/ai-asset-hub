# AI Asset Hub Python SDK and CLI

Python client and `ahub` CLI for the [AI Asset Hub](https://github.com/agentanywhere/ai-asset-hub) REST API.

The complete method and command reference is in
[docs/reference/python-sdk.md](../../docs/reference/python-sdk.md); task-oriented
use is in [docs/how-to/use-the-python-sdk.md](../../docs/how-to/use-the-python-sdk.md).

- **SDK version:** 0.6.0
- **Python:** 3.12
- **Licence:** Apache 2.0

## Install

```bash
# Not on PyPI yet. Install from this repository:
pip install -e sdk/python           # development install from a checkout
pip install "git+https://github.com/agentanywhere/ai-asset-hub.git#subdirectory=sdk/python"
pip install -e "sdk/python[completion]"   # adds shell tab completion
```

The functional harness (`scripts/run_functional_test_cases.py`) installs the editable package into the
harness environment automatically and fails the run if import or the `ahub`
console script is unavailable. Manual installs remain the path for local SDK
development outside the catalogue harness.

## Quick start

```python
from ai_asset_hub import Client, Model, Page

client = Client(base_url="http://localhost:9001", api_key="ahub_...")

# List models (returns a Page dict)
page = client.list_models(q="fraud", limit=10)
print(page["total"], "total models")
for item in page["items"]:
    print(item["id"], item["name"])

# Typed access
typed_page = Page.from_dict(page, Model)
for m in typed_page.items:
    print(m.id, m.name, m.license)

# Auto-paginating iterator
for model in client.iter_models():
    print(model["name"])
```

## Configuration profiles

Create `~/.ahub/config.toml`:

```toml
[default]
base_url = "http://localhost:9001"
api_key  = "ahub_local_..."

[production]
base_url = "https://hub.example.com"
api_key  = "ahub_prod_..."
```

```bash
ahub --profile production model list
```

Environment variables `AHUB_BASE_URL` and `AHUB_API_KEY` take precedence over the config file.

## Asset types

The SDK supports all seven catalogue asset types with identical method patterns:

| Type | List | Get | Create | Update | Archive | Restore | Purge | Versions | Content |
|------|------|-----|--------|--------|---------|---------|-------|----------|---------|
| model | `list_models` | `get_model` | `create_model` | `update_model` | `archive_model` | `restore_model` | `purge_model` | Yes | Yes |
| dataset | `list_datasets` | `get_dataset` | `create_dataset` | `update_dataset` | `archive_dataset` | `restore_dataset` | `purge_dataset` | Yes | No |
| prompt | `list_prompts` | `get_prompt` | `create_prompt` | `update_prompt` | `archive_prompt` | `restore_prompt` | `purge_prompt` | Yes | No |
| application | `list_applications` | `get_application` | `create_application` | `update_application` | `archive_application` | `restore_application` | `purge_application` | Yes | Yes |
| tool | `list_tools` | `get_tool` | `create_tool` | `update_tool` | `archive_tool` | `restore_tool` | `purge_tool` | Yes | Yes |
| artifact | `list_artifacts` | `get_artifact` | `create_artifact` | `update_artifact` | `archive_artifact` | `restore_artifact` | `purge_artifact` | Yes | Yes |
| module | `list_modules` | `get_module` | `create_module` | `update_module` | `archive_module` | `restore_module` | `purge_module` | Approval workflow | No |

## Versions and content

```python
# Create a version
ver = client.create_model_version(model_id, "1.0.0", framework="pytorch", task="classification")

# Upload file content
client.upload_model_content(model_id, ver["id"], "./model.pkl")

# Verify checksum
client.verify_model_content(model_id, ver["id"])

# Download content to a local file (streams through the Hub API)
client.download_model_content(model_id, ver["id"], dest="./model_copy.pkl")

# Or get a presigned object-store URL ({"url": ...})
client.presign_model_download(model_id, ver["id"])

# Large files: presigned upload, PUT the bytes, then commit
slot = client.presign_model_upload(model_id, ver["id"], filename="model.pkl")
# ... PUT the file to slot["upload_url"] ...
client.commit_model_upload(model_id, ver["id"], slot["object_key"])

# Remove a version's content
client.detach_model_content(model_id, ver["id"])

# Transition lifecycle status
client.set_model_version_lifecycle(model_id, ver["id"], "published")
# Transitions the API allows: draft -> published -> deprecated -> retired,
# and deprecated -> published.
```

### Which types have which content methods

| method | types |
|---|---|
| `upload_*_content`, `presign_*_download`, `download_*_content`, `verify_*_content` | model, application, tool, artifact |
| `presign_model_upload`, `commit_model_upload`, `detach_model_content` | model |

The API also has content routes for datasets and modules, and presign, commit
and detach routes for every content type; the SDK does not wrap those yet,
so call them over HTTP. The backend test
`backend/tests/unit/test_sdk_route_contract.py` fails if an SDK method calls
a route the API does not have.

## Retry behaviour

The client automatically retries on HTTP 429 and 5xx responses with exponential backoff:

```python
client = Client(
    base_url="https://hub.example.com",
    api_key="ahub_...",
    max_retries=3,
    backoff_factor=2.0,   # waits: 2s, 4s, 8s
)
```

## Module approval workflow

```python
# Contributor: publish a version (lands in pending_approval)
ver = client.publish_module_version(module_id, "1.0.0", changelog="Initial release")
client.upload_module_package(module_id, ver["id"], "./skill.tar.gz")

# Admin: approve or reject
client.approve_module_version(module_id, ver["id"])
client.reject_module_version(module_id, ver["id"], reason="failed security review")
```

## CLI reference

```text
ahub [--profile PROFILE] [--base-url URL] [--api-key KEY] [--output json|table|yaml] \
     <resource> <action> [args...]
```

### Resource actions

```bash
ahub model list [--limit N] [-q QUERY] [--owner O] [--tag T] [--archived]
ahub model get <id>
ahub model create --name NAME [--description D] [--owner O] [--tags t1,t2] [--license L]
ahub model update <id> --set name=new-name --set description="updated"
ahub model archive <id> [--reason R]
ahub model restore <id>
ahub model purge <id>

ahub model versions <id>
ahub model version-get <id> <version_id>
ahub model version-create <id> --version V [--framework F] [--task T]
ahub model version-delete <id> <version_id>
ahub model version-lifecycle <id> <version_id> --status published   # published | deprecated | retired

ahub model content-upload <id> <version_id> --file ./model.pkl [--replace]
ahub model content-download <id> <version_id> --dest ./model.pkl
ahub model content-verify <id> <version_id>

# The version actions work for: dataset, prompt, application, tool, artifact, module.
# The content-* actions work for: model, application, tool, artifact.
# Module also exposes:
ahub module version-publish <id> --version V [--changelog C]
ahub module version-upload <id> <version_id> --file ./pkg.tar.gz
ahub module version-approve <id> <version_id>
ahub module version-reject <id> <version_id> [--reason R]

ahub search [-q Q] [--type model|dataset|...] [--owner O] [--tag T] [--semantic] [-n N]
```

### Output formats

```bash
ahub --output json model list        # JSON (pipe-friendly)
ahub --output yaml model get <id>    # YAML
ahub --output table model list       # default aligned table
```

### Shell completion

```bash
pip install -e "sdk/python[completion]"
# bash
activate-global-python-argcomplete --dest ~/.bash_completion.d
# zsh
eval "$(register-python-argcomplete ahub)"
```

## Auth

```bash
export AHUB_API_KEY=ahub_...
ahub model list

# Or login interactively
ahub --login model list

# Or use a profile
ahub --profile production model list
```

## CI/CD

See [`examples/ci-cd/`](../../examples/ci-cd/) for complete runnable pipelines for GitHub Actions, Azure Pipelines, and GitLab CI.

Minimal example:

```bash
pip install -e sdk/python
export AHUB_BASE_URL AHUB_API_KEY

MODEL_ID=$(ahub --output json model create --name "my-model-v1" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
VER_ID=$(ahub --output json model version-create "${MODEL_ID}" --version "1.0.0" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
ahub model content-upload "${MODEL_ID}" "${VER_ID}" --file ./model.pkl
ahub model version-lifecycle "${MODEL_ID}" "${VER_ID}" --status published
```

## Running tests

```bash
cd sdk/python
pip install -e ".[dev]"
pytest tests/ -v
```
