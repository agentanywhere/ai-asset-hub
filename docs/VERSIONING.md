# Versions and upgrades

Three things in this repository carry version numbers, and they move
independently. This page says which number means what, where changes are
recorded, and what is promised to stay compatible.

## Which number is which

| thing | where it is set | current value | where you see it |
|---|---|---|---|
| product release line | `VERSION` | `0.7.3` | in the file; no code reads it |
| running product version | `APP_VERSION` build argument of the API image (`backend/Dockerfile`) | `dev` unless you set it | `GET /api/v1/edition` (`version`), `GET /api/health`, the OpenAPI `info.version` |
| Python SDK | `sdk/python/pyproject.toml` and `ai_asset_hub.__version__` | `0.6.0` | `pip show ai-asset-hub` |
| Helm chart | `deploy/helm/ai-asset-hub/Chart.yaml` `version` and `appVersion` | `0.4.0` and `0.3.0` | `helm list` |

Notes:

- Build images with `APP_VERSION` set to the release you are building, for
  example `APP_VERSION=0.7.3 docker compose -f docker-compose.prod.yml build`.
  The development Compose file passes `${APP_VERSION:-dev}`.
- The chart's `appVersion` is not the image tag. Image tags come from
  `api.image.tag` and `frontend.image.tag` in the chart values.
- The `version` field in `frontend/package.json` is a package number with no
  product meaning.
- The generated [API reference](API-REFERENCE.md) shows `Version: dev` because
  it is generated from a source-tree run.

## Where changes are recorded

[CHANGELOG.md](../CHANGELOG.md) lists the changes in each release line. No
container images or PyPI packages are published from this repository; you
build what you deploy, so record the commit and the `APP_VERSION` you built.

## What is promised to stay compatible

From [Extension seams](EXTENDING.md#third-party-implementations-what-we-will-and-will-not-promise):

- **Treated as compatibility surfaces:** the REST API under `/api/v1`, the
  `StorageBackend` protocol and its exception taxonomy, the storage registry
  functions, the plugin seam's function signatures and the
  `COMMERCIAL_ROUTE_MANIFEST` shape. Accepted breaks are recorded in the
  changelog.
- **Not promised:** the database schema and migrations, internal function
  signatures, frontend internals and test helpers.

Deprecations still in place: `?envelope=false` on list endpoints returns a bare
list, logs a warning on every use, and is marked for removal; use the page
envelope.

## Which versions get fixes

Security fixes are made on the latest release of the default branch only.
There is no long-term-support line ([SECURITY.md](../SECURITY.md#supported-version)).

## Upgrading

The API image migrates the database forward every time it starts. Rolling back
means restoring a backup. The full procedure, with backup and rollback limits,
is in [Back up, restore and upgrade](BACKUP-AND-UPGRADE.md#upgrade); Helm
specifics are in [Deploy with Helm](how-to/deploy-with-helm.md#6-upgrade).
