"""Declarative Commercial HTTP surface and Community refusal stubs.

The OSS core deliberately knows the public shape of the Commercial API.  The
optional plugin registers real handlers first; this module adds schema-visible
403 stubs only for manifest entries the plugin did not claim.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
import re

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.core.edition import require_enterprise


RoutePair = tuple[str, str]

# One source of truth for the Commercial HTTP contract. Keep method names
# uppercase and paths fully qualified.
COMMERCIAL_ROUTE_MANIFEST: frozenset[RoutePair] = frozenset(
    {
        ("DELETE", "/api/v1/enterprise/organizations/{organization_id}/scim-group-mappings/{mapping_id}"),
        ("DELETE", "/api/v1/enterprise/organizations/{organization_id}/scim-token"),
        ("DELETE", "/api/v1/enterprise/projects/{project_id}"),
        ("DELETE", "/api/v1/enterprise/projects/{project_id}/members/{user_id}"),
        ("DELETE", "/api/v1/governance/cross-tenant-grants/{grant_id}"),
        ("DELETE", "/api/v1/scim/v2/Groups/{group_id}"),
        ("DELETE", "/api/v1/scim/v2/Users/{user_id}"),
        ("GET", "/api/v1/audit/export/cef"),
        ("GET", "/api/v1/audit/export/pdf"),
        ("GET", "/api/v1/auth/oidc/callback"),
        ("GET", "/api/v1/auth/oidc/config"),
        ("GET", "/api/v1/auth/oidc/start"),
        ("GET", "/api/v1/auth/saml/config"),
        ("GET", "/api/v1/auth/saml/login"),
        ("GET", "/api/v1/auth/saml/metadata"),
        ("GET", "/api/v1/enterprise/integration-sources"),
        ("GET", "/api/v1/enterprise/integration-sources/outbound/jobs/{job_id}"),
        ("GET", "/api/v1/enterprise/integration-sources/{source_id}/entries"),
        ("GET", "/api/v1/enterprise/license-status"),
        ("GET", "/api/v1/enterprise/organizations"),
        ("GET", "/api/v1/enterprise/organizations/{organization_id}/budget-usage"),
        ("GET", "/api/v1/enterprise/organizations/{organization_id}/idp"),
        ("GET", "/api/v1/enterprise/organizations/{organization_id}/policy"),
        ("GET", "/api/v1/enterprise/organizations/{organization_id}/scim-group-mappings"),
        ("GET", "/api/v1/enterprise/projects"),
        ("GET", "/api/v1/enterprise/projects/{project_id}/members"),
        ("GET", "/api/v1/evaluations/benchmark-presets"),
        ("GET", "/api/v1/evaluations/named-harnesses"),
        ("GET", "/api/v1/evaluations/runs"),
        ("GET", "/api/v1/evaluations/runs/{run_id}"),
        ("GET", "/api/v1/experiments/runs"),
        ("GET", "/api/v1/experiments/runs/{run_id}"),
        ("GET", "/api/v1/export/compliance-pack"),
        ("GET", "/api/v1/export/compliance-report/pdf"),
        ("GET", "/api/v1/export/modules"),
        ("GET", "/api/v1/governance/cross-tenant-grants"),
        ("GET", "/api/v1/governance/legal-holds"),
        ("GET", "/api/v1/governance/organizations/{organization_id}/retention-policies"),
        ("GET", "/api/v1/lineage/graph"),
        ("GET", "/api/v1/observability/alert-hints"),
        ("GET", "/api/v1/observability/config-degradation"),
        ("GET", "/api/v1/observability/runtime"),
        ("GET", "/api/v1/observability/stale-assets"),
        ("GET", "/api/v1/scim/v2/Groups"),
        ("GET", "/api/v1/scim/v2/Groups/{group_id}"),
        ("GET", "/api/v1/scim/v2/ResourceTypes"),
        ("GET", "/api/v1/scim/v2/Schemas"),
        ("GET", "/api/v1/scim/v2/ServiceProviderConfig"),
        ("GET", "/api/v1/scim/v2/Users"),
        ("GET", "/api/v1/scim/v2/Users/{user_id}"),
        ("PATCH", "/api/v1/enterprise/organizations/{organization_id}"),
        ("PATCH", "/api/v1/enterprise/projects/{project_id}"),
        ("PATCH", "/api/v1/enterprise/users/{user_id}"),
        ("PATCH", "/api/v1/evaluations/runs/{run_id}"),
        ("PATCH", "/api/v1/experiments/runs/{run_id}"),
        ("PATCH", "/api/v1/governance/catalog-assets/{resource_type}/{asset_id}/approval"),
        ("PATCH", "/api/v1/scim/v2/Groups/{group_id}"),
        ("PATCH", "/api/v1/scim/v2/Users/{user_id}"),
        ("POST", "/api/v1/audit/prune"),
        ("POST", "/api/v1/auth/saml/acs"),
        ("POST", "/api/v1/enterprise/integration-sources"),
        ("POST", "/api/v1/enterprise/integration-sources/outbound/fan-out"),
        ("POST", "/api/v1/enterprise/integration-sources/process-schedules"),
        ("POST", "/api/v1/enterprise/integration-sources/{source_id}/outbound/harbor/models/{model_id}"),
        ("POST", "/api/v1/enterprise/integration-sources/{source_id}/outbound/huggingface/prompts/{prompt_id}"),
        ("POST", "/api/v1/enterprise/integration-sources/{source_id}/outbound/mlflow/models/{model_id}"),
        ("POST", "/api/v1/enterprise/integration-sources/{source_id}/sync"),
        ("POST", "/api/v1/enterprise/organizations"),
        ("POST", "/api/v1/enterprise/organizations/{organization_id}/ldap-sync"),
        ("POST", "/api/v1/enterprise/organizations/{organization_id}/scim-group-mappings"),
        ("POST", "/api/v1/enterprise/organizations/{organization_id}/scim-token"),
        ("POST", "/api/v1/enterprise/projects"),
        ("POST", "/api/v1/enterprise/projects/{project_id}/members"),
        ("POST", "/api/v1/evaluations/benchmark-presets"),
        ("POST", "/api/v1/evaluations/runs"),
        ("POST", "/api/v1/experiments/runs"),
        ("POST", "/api/v1/governance/catalog-retention/apply"),
        ("POST", "/api/v1/governance/cross-tenant-grants"),
        ("POST", "/api/v1/governance/legal-holds"),
        ("POST", "/api/v1/governance/legal-holds/{hold_id}/release"),
        ("POST", "/api/v1/governance/module-package-retention/apply"),
        ("POST", "/api/v1/observability/notifications/test"),
        ("POST", "/api/v1/scim/v2/Groups"),
        ("POST", "/api/v1/scim/v2/Users"),
        ("PUT", "/api/v1/enterprise/organizations/{organization_id}/idp"),
        ("PUT", "/api/v1/enterprise/organizations/{organization_id}/policy"),
        ("PUT", "/api/v1/governance/organizations/{organization_id}/retention-policies/{resource_type}"),
        ("PUT", "/api/v1/scim/v2/Groups/{group_id}"),
        ("PUT", "/api/v1/scim/v2/Users/{user_id}"),
    }
)


def iter_route_pairs(routes: Iterable[object], prefix: str = "") -> Iterator[RoutePair]:
    """Walk FastAPI routes, including 0.140's lazily included routers."""
    for route in routes:
        if isinstance(route, APIRoute):
            for method in route.methods or set():
                if method not in {"HEAD", "OPTIONS"}:
                    yield method, prefix + route.path
            continue
        original_router = getattr(route, "original_router", None)
        include_context = getattr(route, "include_context", None)
        if original_router is not None and include_context is not None:
            yield from iter_route_pairs(
                original_router.routes,
                prefix + include_context.prefix,
            )


def registered_route_pairs(application: FastAPI) -> frozenset[RoutePair]:
    return frozenset(iter_route_pairs(application.routes))


async def _commercial_route_stub() -> None:
    # This is intentionally the real edition gate, not a duplicate 403.
    require_enterprise()
    raise RuntimeError("licensed Commercial route has no registered plugin handler")


def register_commercial_route_stubs(
    application: FastAPI,
    *,
    claimed_routes: Iterable[RoutePair] = (),
) -> None:
    """Register documented refusals only where the plugin claimed no route."""
    unclaimed = COMMERCIAL_ROUTE_MANIFEST.difference(claimed_routes)
    for method, path in sorted(unclaimed):
        path_parameters = [
            {
                "name": name,
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
            }
            for name in re.findall(r"\{([^}]+)\}", path)
        ]
        application.add_api_route(
            path,
            _commercial_route_stub,
            methods=[method],
            include_in_schema=True,
            status_code=403,
            summary="Commercial Edition route",
            description=(
                "Commercial capability stub. The Community Edition always returns "
                "HTTP 403. Install and license the separately distributed Commercial "
                "package to provide this operation."
            ),
            responses={
                403: {
                    "description": (
                        "Community Edition refusal. This feature requires the "
                        "Commercial Edition."
                    )
                }
            },
            openapi_extra={"parameters": path_parameters} if path_parameters else None,
            name=f"commercial_stub_{method.lower()}_{path}",
        )
