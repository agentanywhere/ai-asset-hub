# Python SDK reference

The Python package `ai-asset-hub` (import name `ai_asset_hub`), version 0.6.0,
in `sdk/python`. Source: `sdk/python/src/ai_asset_hub/client.py` (the client),
`sdk/python/src/ai_asset_hub/cli.py` (the `ahub` command),
`sdk/python/src/ai_asset_hub/_config.py` (profiles) and
`sdk/python/src/ai_asset_hub/_http.py` (retries). This page is written from
that source; where the source has docstrings they are reflected here.

Task-oriented use is in [Use the Python SDK and CLI](../how-to/use-the-python-sdk.md).

## Contents

- [Package](#package)
- [Client](#client)
- [Errors](#errors)
- [Retry behaviour](#retry-behaviour)
- [Catalogue methods](#catalogue-methods)
- [Module methods](#module-methods)
- [Search and saved searches](#search-and-saved-searches)
- [Typed models](#typed-models)
- [CLI](#cli)
- [What the SDK does not cover](#what-the-sdk-does-not-cover)

## Package

| item | value |
|---|---|
| distribution name | `ai-asset-hub` |
| version | `0.6.0` (`ai_asset_hub.__version__`) |
| Python | `>=3.12,<3.13` |
| dependencies | `httpx>=0.26`, `pyyaml>=6.0` |
| extras | `completion` (`argcomplete>=3.0`), `dev` (`pytest`, `pytest-httpx`, `pyyaml`) |
| console script | `ahub` (`ai_asset_hub.cli:main`) |
| published to PyPI | no; install from this repository |

Exports: `Client`, `AuthError`, `Page`, and the typed records `Model`,
`ModelVersion`, `Dataset`, `DatasetVersion`, `Prompt`, `PromptVersion`,
`Application`, `ApplicationVersion`, `Tool`, `ToolVersion`, `Artifact`,
`ArtifactVersion`, `Module`, `ModuleVersion`.

## Client

```python
Client(
    base_url: str = "http://localhost:9001",
    api_key: str | None = None,
    timeout: float = 30.0,
    max_retries: int = 3,
    backoff_factor: float = 1.0,
)
```

| parameter | meaning |
|---|---|
| `base_url` | root URL of the Hub, without `/api/v1`; a trailing slash is removed |
| `api_key` | sent as `X-API-Key`; when set, it takes precedence over a login token |
| `timeout` | request timeout in seconds; uploads use 300 seconds |
| `max_retries`, `backoff_factor` | see [Retry behaviour](#retry-behaviour) |

| method | does |
|---|---|
| `login(email, password)` | `POST /api/v1/auth/login` with form fields; stores the access token and returns the response, `{"access_token": …, "token_type": "bearer"}` |
| `close()` | closes the underlying HTTP session |

`Client` is a context manager: `with Client(...) as client:` closes it on exit.
Every method returns the decoded JSON response as `dict` or `list`, or `None`
for HTTP 204.

## Errors

| exception | raised when |
|---|---|
| `ai_asset_hub.AuthError` | the Hub answers HTTP 401; carries `status_code` and `body` |
| `httpx.HTTPStatusError` | any other 4xx or 5xx, after retries |
| `FileNotFoundError` | an upload's local file does not exist |

The Hub's problem responses arrive in `HTTPStatusError.response.json()` as
`{"detail": {"detail": …, "code": …, "field": …}}`. Codes are listed in
[Errors and status codes](errors.md).

## Retry behaviour

Every request, of any HTTP method, goes through a retry transport. A response
of 429, 500, 502, 503 or 504 is retried up to `max_retries` times. The wait
before retry *n* (from 0) is `backoff_factor * 2**n` seconds, capped at 60; on
429 a numeric `Retry-After` header replaces that wait. After the last attempt
the response is returned and raised as an error.

Because `POST` is retried too, a create that reached the database before a 5xx
can be retried and then fail with HTTP 400 `asset.name_taken`. Treat that
error on a retried create as "possibly already created" and look the asset up
by name.

## Catalogue methods

The same pattern exists for each family. Replace `{t}` with the singular name
and `{ts}` with the plural.

| method | HTTP call | families |
|---|---|---|
| `list_{ts}(*, skip=0, limit=50, q=None, owner=None, tag=None, archived=None)` | `GET /{ts}` | all seven (modules differ, see below) |
| `iter_{ts}(**filters)` | pages through `GET /{ts}` | all seven |
| `get_{t}(id)` | `GET /{ts}/{id}` | all seven |
| `create_{t}(name, description=None, owner=None, tags=None, **extra)` | `POST /{ts}` | all seven |
| `update_{t}(id, **fields)` | `PATCH /{ts}/{id}` | all seven |
| `archive_{t}(id, reason=None)` | `DELETE /{ts}/{id}` | all seven |
| `restore_{t}(id)` | `POST /{ts}/{id}/restore` | all seven |
| `purge_{t}(id)` | `DELETE /{ts}/{id}/purge` | all seven |
| `list_{t}_versions(id, *, skip=0, limit=50)` | `GET /{ts}/{id}/versions` | all seven |
| `iter_{t}_versions(id)` | pages through the versions list | all but modules |
| `get_{t}_version(id, version_id)` | `GET /{ts}/{id}/versions/{version_id}` | all seven |
| `create_{t}_version(id, version, **extra)` | `POST /{ts}/{id}/versions` | all but modules |
| `delete_{t}_version(id, version_id)` | `DELETE /{ts}/{id}/versions/{version_id}` (draft only) | all seven |
| `set_{t}_version_lifecycle(id, version_id, status)` | `POST …/lifecycle` with `{"status": status}` | all seven |
| `upload_{t}_content(id, version_id, file_path, replace=False)` | `POST …/content/upload` (multipart) | model, application, tool, artifact |
| `verify_{t}_content(id, version_id)` | `POST …/content/verify` | model, application, tool, artifact |
| `presign_{t}_download(id, version_id)` | `GET …/content/download-url`; returns `{"url": …}` | model, application, tool, artifact |
| `download_{t}_content(id, version_id, dest)` | streams `GET …/content/download` through the Hub to a path or a writable binary stream | model, application, tool, artifact |
| `presign_model_upload(id, version_id, filename="blob.bin", replace=False)` | `POST …/content/presign-upload?filename=…&replace=…`; returns `upload_url`, `object_key`, `expires_seconds` | model |
| `commit_model_upload(id, version_id, object_key, *, checksum_sha256=None, content_type=None, expected_size=None)` | `POST …/content/commit` after you PUT the bytes | model |
| `detach_model_content(id, version_id)` | `DELETE …/content`; returns `None` | model |

`create_{t}_version` for modules is `create_module_version`, the same route as
`publish_module_version` (see below).

Family-specific parameters:

| method | extra named parameters |
|---|---|
| `create_model` | `license` |
| `create_model_version` | `framework`, `task` |
| `create_prompt_version` | `template` |
| `create_tool`, `create_artifact` | `type` |
| `create_module` | `org_scope`, `project_scope` |

`**extra` is copied into the request body unchanged, so any field the API's
create schema accepts can be passed by name, for example
`create_model(..., model_card={...})` or `create_model_version(..., changelog="…")`.
The create schemas forbid unknown fields, so a misspelt name gets HTTP 422.

`list_{ts}` returns the API's page envelope, `{"items": [...], "total": n,
"skip": s, "limit": l}`. `iter_{ts}` and `iter_{t}_versions` follow `skip`
until a short page or `total` is reached.

Backward-compatible aliases from version 0.3 return a plain list:
`get_models`, `get_datasets`, `get_prompts`, `get_artifacts`, `get_modules`.

## Module methods

Modules have an approval gate, so their versions use their own routes.

| method | HTTP call | role |
|---|---|---|
| `list_modules(q=None, org_scope=None, project_scope=None, skip=0, limit=50)` | `GET /modules` | any |
| `publish_module_version(id, version, changelog=None, compatibility=None, dependencies=None)` | `POST /modules/{id}/versions`; the version starts `pending_approval` | editor, admin |
| `upload_module_package(id, version_id, file_path)` | `POST /modules/{id}/versions/{version_id}/upload` | editor, admin |
| `approve_module_version(id, version_id)` | `POST …/approve`; needs an uploaded package | admin |
| `reject_module_version(id, version_id, reason=None)` | `POST …/reject` | admin |
| `create_module_version(id, version, **extra)` | the same route as `publish_module_version`, with any extra body fields | editor, admin |
| `list_module_versions(id, *, skip=0, limit=50)` | `GET /modules/{id}/versions` | any |
| `get_module_version(id, version_id)` | `GET /modules/{id}/versions/{version_id}` | any |
| `set_module_version_lifecycle(id, version_id, status)` | `POST …/lifecycle`; `published` needs approval first | editor, admin |
| `delete_module_version(id, version_id)` | `DELETE /modules/{id}/versions/{version_id}` (draft only) | editor, admin |

`org_scope` and `project_scope` are module fields; in Community they do not
create tenant isolation.

## Search and saved searches

| method | HTTP call |
|---|---|
| `search(q=None, asset_type=None, owner=None, tag=None, semantic=False, limit=50)` | `GET /search`; returns a list |
| `get_saved_searches()` | `GET /saved-searches` |
| `create_saved_search(name, *, params, **extra)` | `POST /saved-searches` |
| `delete_saved_search(saved_search_id)` | `DELETE /saved-searches/{id}` |

`semantic=True` only changes results when the Hub has `OPENAI_API_KEY`
configured; otherwise search is keyword-only.

## Typed models

`ai_asset_hub.models` defines dataclasses for each family and its versions,
and `Page`. Methods return plain dictionaries; convert when you want
attributes:

```python
from ai_asset_hub import Model, Page

page = Page.from_dict(client.list_models(limit=10), Model)
for model in page.items:
    print(model.id, model.name, model.license)
```

## CLI

```text
ahub [--profile PROFILE] [--base-url URL] [--api-key KEY] [--login]
     [--output {json,table,yaml}] <resource> <action> [arguments]
```

Global options go before the resource. Resources: `model`, `dataset`,
`prompt`, `application`, `tool`, `artifact`, `module`, and the flat `search`.
Exit status is 0 on success and 1 when a call or login fails, with the message
on standard error. A command-line usage error exits with argparse's status 2.

| action | arguments | resources |
|---|---|---|
| `list` | `[--limit N] [--skip N] [-q Q] [--owner O] [--tag T] [--archived]` | all |
| `get` | `ID` | all |
| `create` | `--name NAME [-d DESCRIPTION] [--owner O] [--tags a,b] [--license L] [--set key=value ...]` | all |
| `update` | `ID --set key=value [--set ...]` | all |
| `archive` | `ID [-r REASON]` | all |
| `restore` | `ID` | all |
| `purge` | `ID` | all |
| `versions` | `ID [--limit N] [--skip N]` | all |
| `version-get` | `ID VERSION_ID` | all |
| `version-create` | `ID -v VERSION [--framework F] [--task T] [--template TEXT] [--changelog C] [--set key=value]` | all |
| `version-delete` | `ID VERSION_ID` | all |
| `version-lifecycle` | `ID VERSION_ID -s {published,deprecated,retired}` | all |
| `content-upload` | `ID VERSION_ID -f PATH [--replace]` | `model`, `application`, `tool`, `artifact` |
| `content-download` | `ID VERSION_ID -o PATH`; streams through the Hub | same |
| `content-verify` | `ID VERSION_ID` | same |
| `version-publish` | `ID -v VERSION [--changelog C]` | `module` |
| `version-upload` | `ID VERSION_ID -f PATH` | `module` |
| `version-approve` | `ID VERSION_ID` | `module` |
| `version-reject` | `ID VERSION_ID [--reason R]` | `module` |

`version-lifecycle` accepts the targets the API allows: `draft → published`,
`published → deprecated`, and `deprecated → published` or `retired`.

`ahub search [-q Q] [--type {model,dataset,prompt,application,tool,artifact}] [--owner O] [--tag T] [--semantic] [-n N]`
searches across families; `-n` defaults to 20.

Configuration: `~/.ahub/config.toml` with one table per profile
(`base_url`, `api_key`), and the environment variables `AHUB_BASE_URL` and
`AHUB_API_KEY`. Precedence is flag, then environment, then profile, then the
default `http://localhost:9001`.

## What the SDK does not cover

SDK 0.6.0 calls only routes the API has; `backend/tests/unit/test_sdk_route_contract.py`
checks every route it calls against the API's OpenAPI schema. Some API
operations have no SDK method:

| not wrapped | use instead |
|---|---|
| content upload, download, verify or detach for datasets; presign, commit and detach for families other than models | the content routes in the [API tour](api-tour.md#content) |
| external-URI, endpoint, inline and artefact-reference content | `POST …/content/external-uri`, `…/endpoint`, `…/inline`, `…/artifact-ref` |
| version `PATCH` (for example `metadata` or `changelog`) | `PATCH /{family}/{id}/versions/{version_id}` |
| lineage, audit, users, API keys, the edition endpoint | the API, with `httpx` as in [the SDK how-to](../how-to/use-the-python-sdk.md#4-call-the-api-for-what-the-sdk-does-not-wrap) |
