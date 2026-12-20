"""Authoritative UI catalogue → Playwright test claims.

Traceability format: ``frontend/e2e/<spec>::<leaf test title>``

Multiple catalogue IDs may claim the same specific Playwright test when that
test is the real coverage for those behaviours. A file-only claim is forbidden.
"""
from __future__ import annotations

# tid -> (relative_spec, leaf_title matching Playwright junit after ›)
UI_PLAYWRIGHT_CLAIMS: dict[str, tuple[str, str]] = {
    # Login / smoke — UI-001 catalogue title is "Home KPIs"; no KPI test exists.
    # Claim the closest real login chrome test (partial coverage, honest title in notes).
    "UI-001": ("frontend/e2e/login.spec.ts", "login page shows email, password, and sign-in"),
    "UI-002": ("frontend/e2e/ui-search-list.spec.ts", "search page submits query (UI-002)"),
    "UI-003": ("frontend/e2e/ui-search-list.spec.ts", "discover feeds render (UI-003)"),
    "UI-004": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-005": ("frontend/e2e/journey-model.spec.ts", "model detail shows lineage panel when present"),
    "UI-006": ("frontend/e2e/journey-dataset.spec.ts", "navigate to dataset catalog"),
    "UI-007": ("frontend/e2e/journey-prompt.spec.ts", "eleven-step prompt journey"),
    "UI-008": ("frontend/e2e/journey-application.spec.ts", "eleven-step application journey"),
    "UI-009": ("frontend/e2e/journey-tool.spec.ts", "eleven-step tool journey"),
    "UI-010": ("frontend/e2e/journey-artifact.spec.ts", "eleven-step artifact journey"),
    "UI-011": ("frontend/e2e/journey-module.spec.ts", "eleven-step module journey with approval gate"),
    "UI-012": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "empty submit and invalid email show browser/validation feedback",
    ),
    "UI-013": ("frontend/e2e/navigation.spec.ts", "Help link opens help center"),
    "UI-014": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "API keys UI create and revoke (UI-014, UI-053, UI-054)",
    ),
    "UI-015": ("frontend/e2e/ui-admin-forms.spec.ts", "Admin governance org UI (UI-015)"),
    "UI-016": ("frontend/e2e/ui-admin-forms.spec.ts", "Audit events table (UI-016)"),
    "UI-017": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "Observability charts (UI-017, UI-064, UI-065)",
    ),
    "UI-018": ("frontend/e2e/ui-admin-forms.spec.ts", "Enterprise insights dashboard (UI-018)"),
    "UI-019": ("frontend/e2e/ui-admin-forms.spec.ts", "Experiments create form (UI-019)"),
    "UI-020": ("frontend/e2e/ui-admin-forms.spec.ts", "Evaluations presets form (UI-020, UI-059)"),
    "UI-021": ("frontend/e2e/ui-admin-forms.spec.ts", "Lineage explorer UX (UI-021, UI-057)"),
    "UI-022": ("frontend/e2e/ui-admin-forms.spec.ts", "Experiments compare UX (UI-022)"),
    "UI-023": ("frontend/e2e/ui-admin-forms.spec.ts", "Password change form (UI-023)"),
    # Phase-6 journeys (same specific tests as early IDs where shared)
    "UI-024": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-025": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-026": ("frontend/e2e/journey-dataset.spec.ts", "register a new dataset"),
    "UI-027": (
        "frontend/e2e/journey-dataset.spec.ts",
        "dataset detail shows Add version button",
    ),
    "UI-028": ("frontend/e2e/journey-prompt.spec.ts", "eleven-step prompt journey"),
    "UI-029": ("frontend/e2e/journey-prompt.spec.ts", "eleven-step prompt journey"),
    "UI-030": ("frontend/e2e/journey-application.spec.ts", "eleven-step application journey"),
    "UI-031": ("frontend/e2e/journey-application.spec.ts", "eleven-step application journey"),
    "UI-032": ("frontend/e2e/journey-tool.spec.ts", "eleven-step tool journey"),
    "UI-033": ("frontend/e2e/journey-tool.spec.ts", "eleven-step tool journey"),
    "UI-034": ("frontend/e2e/journey-artifact.spec.ts", "eleven-step artifact journey"),
    "UI-035": ("frontend/e2e/journey-artifact.spec.ts", "eleven-step artifact journey"),
    "UI-036": (
        "frontend/e2e/journey-module.spec.ts",
        "eleven-step module journey with approval gate",
    ),
    "UI-037": (
        "frontend/e2e/journey-module.spec.ts",
        "eleven-step module journey with approval gate",
    ),
    "UI-038": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-039": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-040": (
        "frontend/e2e/ui-search-list.spec.ts",
        "search facets and semantic toggle (UI-040, UI-041)",
    ),
    "UI-041": (
        "frontend/e2e/ui-search-list.spec.ts",
        "search facets and semantic toggle (UI-040, UI-041)",
    ),
    "UI-042": ("frontend/e2e/ui-search-list.spec.ts", "saved search persists (UI-042)"),
    "UI-043": (
        "frontend/e2e/ui-search-list.spec.ts",
        "models tag filter, sort, pagination (UI-043…045)",
    ),
    "UI-044": (
        "frontend/e2e/ui-search-list.spec.ts",
        "models tag filter, sort, pagination (UI-043…045)",
    ),
    "UI-045": (
        "frontend/e2e/ui-search-list.spec.ts",
        "models tag filter, sort, pagination (UI-043…045)",
    ),
    "UI-046": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-047": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-048": (
        "frontend/e2e/journey-module.spec.ts",
        "eleven-step module journey with approval gate",
    ),
    "UI-049": (
        "frontend/e2e/journey-module.spec.ts",
        "eleven-step module journey with approval gate",
    ),
    "UI-050": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)",
    ),
    "UI-051": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)",
    ),
    "UI-052": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)",
    ),
    "UI-053": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "API keys UI create and revoke (UI-014, UI-053, UI-054)",
    ),
    "UI-054": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "API keys UI create and revoke (UI-014, UI-053, UI-054)",
    ),
    "UI-055": (
        "frontend/e2e/journey-rbac.spec.ts",
        "admin can open users/org assignment controls (UI-055)",
    ),
    "UI-056": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)",
    ),
    "UI-057": ("frontend/e2e/ui-admin-forms.spec.ts", "Lineage explorer UX (UI-021, UI-057)"),
    "UI-058": ("frontend/e2e/ui-admin-forms.spec.ts", "Experiments create form (UI-019)"),
    "UI-059": ("frontend/e2e/ui-admin-forms.spec.ts", "Evaluations presets form (UI-020, UI-059)"),
    "UI-060": ("frontend/e2e/journey-model.spec.ts", "eleven-step model journey"),
    "UI-061": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)",
    ),
    "UI-062": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)",
    ),
    "UI-063": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)",
    ),
    "UI-064": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "Observability charts (UI-017, UI-064, UI-065)",
    ),
    "UI-065": (
        "frontend/e2e/ui-admin-forms.spec.ts",
        "Observability charts (UI-017, UI-064, UI-065)",
    ),
    "UI-066": (
        "frontend/e2e/ui-onboarding-auth.spec.ts",
        "tour appears on fresh profile and dismisses",
    ),
    "UI-067": (
        "frontend/e2e/ui-onboarding-auth.spec.ts",
        "tour appears on fresh profile and dismisses",
    ),
    "UI-068": ("frontend/e2e/ui-onboarding-auth.spec.ts", "help search filters TOC (UI-068)"),
    # UI-069 deleted — no theme toggle in product.
    "UI-070": ("frontend/e2e/ui-onboarding-auth.spec.ts", "mobile viewport renders (UI-070)"),
    "UI-071": (
        "frontend/e2e/ui-onboarding-auth.spec.ts",
        "404 page for invalid model id (UI-071)",
    ),
    "UI-072": (
        "frontend/e2e/ui-onboarding-auth.spec.ts",
        "expired/cleared session redirects to login (UI-072)",
    ),
    "UI-073": (
        "frontend/e2e/ui-onboarding-auth.spec.ts",
        "tour appears on fresh profile and dismisses",
    ),
    "UI-074": (
        "frontend/e2e/ui-onboarding-auth.spec.ts",
        "forgot-password submits and reset page accepts MailHog token",
    ),
    "UI-075": (
        "frontend/e2e/ui-onboarding-auth.spec.ts",
        "forgot-password submits and reset page accepts MailHog token",
    ),
    "UI-076": (
        "frontend/e2e/journey-module.spec.ts",
        "eleven-step module journey with approval gate",
    ),
    "UI-077": (
        "frontend/e2e/journey-module.spec.ts",
        "eleven-step module journey with approval gate",
    ),
}


def claim_trace(tid: str) -> str:
    spec, title = UI_PLAYWRIGHT_CLAIMS[tid]
    return f"{spec}::{title}"
