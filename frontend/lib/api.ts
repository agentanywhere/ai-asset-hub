// Client: same-origin /api/v1 so auth cookie is sent (next.config rewrites). Server: full backend URL.
const API_BASE = typeof window !== 'undefined'
  ? '/api/v1'
  : `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:9001'}/api/v1`;

export type DashboardStats = {
  models: number;
  prompts: number;
  datasets: number;
  applications: number;
  tools: number;
  artifacts: number;
  modules: number;
};

export type SearchResultItem = {
  asset_type: string;
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  tags: string[] | null;
};

export type ModelVersion = {
  id: string;
  model_id: string;
  version: string;
  framework: string | null;
  task: string | null;
  metadata: Record<string, unknown> | null;
  content_kind?: string | null;
  storage_path?: string | null;
  external_uri?: string | null;
  lifecycle_status?: string | null;
  created_at: string;
};

export type Model = {
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  license: string | null;
  tags: string[] | null;
  model_card?: Record<string, unknown> | null;
  data_sensitivity?: string | null;
  eu_ai_act_risk_category?: string | null;
  governance_attestation?: Record<string, unknown> | null;
  jurisdiction?: string | null;
  data_residency_region?: string | null;
  sovereignty_class?: string | null;
  is_public?: boolean;
  organization_id?: string | null;
  approval_status?: string;
  created_at: string;
  versions: ModelVersion[];
};

export type PromptVersion = {
  id: string;
  prompt_id: string;
  version: string;
  template: string;
  variables: string[] | null;
  metadata: Record<string, unknown> | null;
  lifecycle_status?: string | null;
  created_at: string;
};

export type Prompt = {
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  tags: string[] | null;
  created_at: string;
  versions: PromptVersion[];
};

export type DatasetVersion = {
  id: string;
  dataset_id: string;
  version: string;
  type: string | null;
  format: string | null;
  storage_path: string | null;
  metadata: Record<string, unknown> | null;
  lifecycle_status?: string | null;
  created_at: string;
};

export type Dataset = {
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  tags: string[] | null;
  created_at: string;
  versions: DatasetVersion[];
};

export type UserRead = {
  id: string;
  email: string;
  role: string;
  full_name: string | null;
  is_active: boolean;
  organization_id?: string | null;
};

export type ApiKeyRead = {
  id: string;
  name: string | null;
  key_prefix: string;
  created_at: string;
  revoked: boolean;
};

export type ApiKeyCreated = {
  id: string;
  name: string | null;
  key: string;
  key_prefix: string;
};

export type AuditEventRead = {
  id: string;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
};

/** Shared content-block fields on versioned catalogue rows. */
export type ContentBlockFields = {
  content_kind?: string | null;
  storage_path?: string | null;
  external_uri?: string | null;
  artifact_id?: string | null;
  inline_content?: string | null;
  endpoint_url?: string | null;
  checksum_sha256?: string | null;
  checksum_verified_at?: string | null;
  file_size?: number | null;
  content_type?: string | null;
  media_type?: string | null;
  lifecycle_status?: string | null;
};

export type ApplicationVersion = ContentBlockFields & {
  id: string;
  application_id: string;
  version: string;
  changelog?: string | null;
  deployment_environment?: string | null;
  metadata_?: Record<string, unknown> | null;
  created_at: string;
};

export type Application = {
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  tags: string[] | null;
  task: string | null;
  framework: string | null;
  license: string | null;
  status: string | null;
  metadata_: Record<string, unknown> | null;
  eu_ai_act_risk_category?: string | null;
  governance_attestation?: Record<string, unknown> | null;
  approval_status?: string;
  archived_at?: string | null;
  created_at: string;
  versions?: ApplicationVersion[];
};

export type ToolVersion = ContentBlockFields & {
  id: string;
  tool_id: string;
  version: string;
  changelog?: string | null;
  deployment_environment?: string | null;
  metadata_?: Record<string, unknown> | null;
  created_at: string;
};

export type Tool = {
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  tags: string[] | null;
  type_: string | null;
  task: string | null;
  framework: string | null;
  license: string | null;
  status: string | null;
  metadata_: Record<string, unknown> | null;
  eu_ai_act_risk_category?: string | null;
  governance_attestation?: Record<string, unknown> | null;
  approval_status?: string;
  archived_at?: string | null;
  created_at: string;
  versions?: ToolVersion[];
};

export type LineageNode = { asset_type: string; id: string; name: string };
export type LineageEdge = {
  id: string;
  from_asset_type: string;
  from_asset_id: string;
  to_asset_type: string;
  to_asset_id: string;
  relation: string;
  created_at: string;
};
export type LineageGraph = {
  center_type: string;
  center_id: string;
  edges: LineageEdge[];
  nodes: LineageNode[];
};

export type ExperimentRun = {
  id: string;
  name: string;
  status: string;
  model_id: string | null;
  dataset_id: string | null;
  project_id: string | null;
  organization_id: string | null;
  params: Record<string, unknown> | null;
  metrics: Record<string, unknown> | null;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
};

export type EvaluationRun = {
  id: string;
  organization_id: string | null;
  name: string;
  benchmark_name: string | null;
  model_id: string | null;
  dataset_id: string | null;
  prompt_id: string | null;
  passed: boolean | null;
  metrics: Record<string, unknown> | null;
  details: Record<string, unknown> | null;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
};

export type BenchmarkPreset = {
  id: string;
  organization_id: string | null;
  slug: string;
  name: string;
  description: string | null;
  preset_config: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
};

export type OrgDashboardTopUser = {
  user_id: string;
  count: number;
};

export type OrgDashboard = {
  organization_id: string | null;
  usage_event_totals: AnalyticsEventCount[];
  top_assets_view: AnalyticsTopAsset[];
  top_assets_download: AnalyticsTopAsset[];
  usage_retention_buckets: { bucket: string; count: number }[];
  experiment_runs_count: number;
  evaluation_runs_count: number;
  artifact_module_storage_bytes?: number;
  catalog_usage_events_last_24h?: number;
  catalog_usage_events_last_7d?: number;
  top_users_by_catalog_events?: OrgDashboardTopUser[];
};

export type AuditExportFilters = {
  action?: string;
  resource_type?: string;
  actor_user_id?: string;
  since?: string;
  until?: string;
  limit?: number;
};

export type Project = {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  max_catalog_assets?: number | null;
  created_at: string;
  updated_at: string;
};

export type ProjectMember = {
  user_id: string;
};

/**
 * On artifact versions `artifact_id` is the parent artifact FK, not the
 * `artifact_ref` content pointer that ContentBlockFields carries for the other
 * asset types, so the pointer field is omitted to keep the meaning unambiguous.
 */
export type ArtifactVersion = Omit<ContentBlockFields, 'artifact_id'> & {
  id: string;
  artifact_id: string;
  version: string;
  changelog?: string | null;
  metadata_?: Record<string, unknown> | null;
  created_at: string;
};

export type Artifact = {
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  tags: string[] | null;
  type_: string | null;
  storage_path: string | null;
  file_size: number | null;
  content_type: string | null;
  metadata_: Record<string, unknown> | null;
  approval_status?: string;
  archived_at?: string | null;
  created_at: string;
  versions?: ArtifactVersion[];
};

export type ContentVerifyResult = {
  ok: boolean;
  content_kind: string;
  detail: string;
  http_status?: number | null;
  etag?: string | null;
  content_length?: number | null;
  checksum_sha256?: string | null;
  checksum_match?: boolean | null;
};

export type CatalogAssetType =
  | 'models'
  | 'datasets'
  | 'prompts'
  | 'applications'
  | 'tools'
  | 'artifacts'
  | 'modules';

export type SavedSearch = {
  id: string;
  user_id: string;
  name: string;
  params: Record<string, string>;
};

export type AnalyticsEventCount = {
  event_type: string;
  count: number;
};

export type AnalyticsTopAsset = {
  asset_type: string;
  asset_id: string;
  count: number;
};

export type ModuleAsset = {
  id: string;
  name: string;
  description: string | null;
  owner: string | null;
  tags: string[] | null;
  org_scope: string | null;
  project_scope: string | null;
  visibility: string;
  created_by_user_id: string | null;
  organization_id?: string | null;
  project_id?: string | null;
  /** Catalogue approval is version-scoped for modules; optional when present. */
  approval_status?: string;
  archived_at?: string | null;
  created_at: string;
  versions?: ModuleVersion[];
};

export type ModuleVersion = ContentBlockFields & {
  id: string;
  module_id: string;
  version: string;
  changelog: string | null;
  compatibility: Record<string, unknown> | null;
  dependencies: Record<string, unknown>[] | null;
  file_size: number | null;
  content_type: string | null;
  publish_status: string;
  requested_by_user_id: string | null;
  approved_by_user_id: string | null;
  approved_at: string | null;
  rejection_reason: string | null;
  sbom_json?: Record<string, unknown> | null;
  signature_b64?: string | null;
  signing_key_id?: string | null;
  created_at: string;
};

export type LoginBranding = {
  product_name?: string | null;
  tagline?: string | null;
  sso_button_label?: string | null;
};

export type EditionInfo = {
  edition: string;
  /** Product version from APP_VERSION (build-injected). Not frontend/package.json. */
  version?: string;
  tenant_isolation_mode?: string;
  /** Server has SMTP_HOST set (mail may still fail on relay/firewall). */
  smtp_configured?: boolean;
  /** URL embedded in password-reset emails; must match the UI origin users open. */
  frontend_base_url?: string;
  login_branding?: LoginBranding | null;
  /** When set, login may show a demo panel (Phase C2 backend). Absent or null hides it. */
  demo_credentials?: { email: string; password: string } | null;
  /** Enterprise: absolute SCIM 2.0 base (…/scim/v2). Depends on API_PUBLIC_URL. */
  scim_service_root?: string;
  license_enforcement?: boolean;
  license_valid?: boolean;
};

export type OrganizationSummary = {
  id: string;
  name: string;
  slug: string;
  max_catalog_assets?: number | null;
  max_artifact_storage_bytes?: number | null;
  kms_key_reference?: string | null;
  data_processing_region?: string | null;
  dpdp_grievance_contact?: string | null;
  monthly_embedding_budget?: number | null;
  monthly_external_api_budget?: number | null;
  /** Enterprise SCIM: whether a bearer token is configured (hash not exposed). */
  scim_token_configured?: boolean;
};

export type OrganizationPolicy = {
  organization_id: string;
  allowed_sensitivity_levels: string[];
  blocked_license_substrings: string[];
  allow_export_controlled: boolean;
  catalog_requires_approval: boolean;
};

export type IntegrationSource = {
  id: string;
  organization_id: string;
  kind: string;
  name: string;
  base_url: string;
  credential_env_var: string | null;
  extra_config: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
};

export type ExternalCatalogEntry = {
  id: string;
  integration_source_id: string;
  external_key: string;
  name: string;
  description: string | null;
  uri: string | null;
  synced_at: string;
};

export type PendingModuleApproval = {
  id: string;
  module_id: string;
  module_name: string;
  version: string;
  requested_by_user_id: string | null;
  created_at: string;
};

/** Paginated envelope returned by catalogue list endpoints. */
export type Page<T> = {
  items: T[];
  total: number;
  skip: number;
  limit: number;
};

/** Unwrap a paginated envelope `{ items, total, skip, limit }` to a plain array.
 * Catalogue list endpoints now return an envelope by default; callers still receive T[]. */
function unwrapItems<T>(data: unknown): T[] {
  if (data && typeof data === 'object' && !Array.isArray(data) && 'items' in (data as object)) {
    return (data as { items: T[] }).items;
  }
  return data as T[];
}

/** Fetch the raw paginated envelope (items + total). Callers that need total for pagination. */
async function fetchPage<T>(path: string, cookie?: string): Promise<Page<T>> {
  const data = await fetchApi<unknown>(path, cookie ? { cookie } : undefined);
  if (data && typeof data === 'object' && !Array.isArray(data) && 'items' in (data as object)) {
    return data as Page<T>;
  }
  const items = data as T[];
  return { items, total: items.length, skip: 0, limit: items.length };
}

/**
 * Message for a failed API response.
 *
 * The API always answers errors with JSON. A 5xx whose body is not JSON came
 * from something in front of it: the Next.js rewrite proxy answers a plain
 * "Internal Server Error" when the API is down, drops the connection or takes
 * longer than 30 seconds, and reverse proxies send HTML 502/503/504 pages. Say
 * that the API could not be reached, and where to look, instead of echoing it.
 */
export function apiErrorMessage(status: number, text: string): string {
  let body: { detail?: unknown };
  try {
    body = JSON.parse(text) as { detail?: unknown };
  } catch {
    if (status >= 500) {
      return (
        `The Hub's API server could not be reached (HTTP ${status}). ` +
        'If you run the Hub with Docker Compose, check `docker compose ps` and `docker compose logs api`.'
      );
    }
    return text || `HTTP ${status}`;
  }
  const d = body?.detail;
  if (typeof d === 'string') return d;
  if (d && typeof d === 'object' && !Array.isArray(d)) {
    const obj = d as { message?: unknown; detail?: unknown; code?: unknown };
    // Problem-details: prefer human detail, then message, then code.
    if (typeof obj.detail === 'string' && obj.detail.trim()) return obj.detail;
    if (typeof obj.message === 'string' && obj.message.trim()) return obj.message;
    if (typeof obj.code === 'string' && obj.code.trim()) return obj.code;
  } else if (Array.isArray(d)) {
    return d
      .map((item) =>
        typeof item === 'object' && item !== null && 'msg' in item
          ? String((item as { msg: unknown }).msg)
          : JSON.stringify(item),
      )
      .join('; ');
  }
  return text || `HTTP ${status}`;
}

async function fetchApi<T>(path: string, options?: RequestInit & { cookie?: string }): Promise<T> {
  const { cookie, ...rest } = options || {};
  const url = `${API_BASE}${path}`;
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...(rest.headers as Record<string, string>) };
  if (cookie) headers['Cookie'] = cookie;
  const res = await fetch(url, {
    ...rest,
    headers,
    credentials: typeof window !== 'undefined' ? 'include' : undefined,
  });
  if (!res.ok) {
    throw new Error(apiErrorMessage(res.status, await res.text()));
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

function searchParams(params: Record<string, string | number | boolean | undefined>): string {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v === undefined || v === '') return;
    // Backend list filter is `archived`; UI helpers historically used include_archived.
    const key = k === 'include_archived' ? 'archived' : k;
    p.set(key, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : '';
}

type SearchQuery = {
  q?: string;
  asset_type?: string;
  owner?: string;
  tag?: string;
  task?: string;
  framework?: string;
  license?: string;
  status?: string;
  semantic?: boolean;
  limit?: number;
};

export const api = {
  login: (email: string, password: string) =>
    fetchApi<{ access_token: string }>('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ username: email, password }),
    }),
  logout: () => fetchApi<{ status: string }>('/auth/logout', { method: 'POST', credentials: 'include' }),
  changePassword: (body: { current_password: string; new_password: string }) =>
    fetchApi<{ status: string }>('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  forgotPassword: (body: { email: string }) =>
    fetchApi<{ status: string; reset_url?: string }>('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  resetPassword: (body: { token: string; new_password: string }) =>
    fetchApi<{ status: string }>('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getMe: (cookie?: string) => fetchApi<UserRead>('/auth/me', cookie ? { cookie } : undefined),
  listUsers: (cookie?: string) =>
    fetchApi<UserRead[]>('/auth/users', cookie ? { cookie } : { credentials: 'include' }),
  registerUser: (body: { email: string; password: string; full_name?: string | null; role?: string }, cookie?: string) =>
    fetchApi<UserRead>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : { credentials: 'include' }),
    }),
  getStats: (cookie?: string) => fetchApi<DashboardStats>('/dashboard/stats', cookie ? { cookie } : undefined),
  seedDemo: (cookie?: string) =>
    fetchApi<{ status: string }>('/demo/seed', { method: 'POST', ...(cookie ? { cookie } : {}) }),
  search: (
    params: SearchQuery,    cookie?: string
  ) =>
    fetchApi<SearchResultItem[]>(
      `/search${searchParams({
        ...params,
        semantic: params.semantic === true ? 'true' : undefined,
      })}`,
      cookie ? { cookie } : undefined
    ),
  /** Like `search`, plus why a requested semantic search fell back to keyword matching (if it did). */
  searchWithFallback: async (
    params: SearchQuery,
    cookie?: string
  ): Promise<{ results: SearchResultItem[]; semanticFallback: 'not_configured' | 'no_matches' | null }> => {
    const res = await fetch(
      `${API_BASE}/search${searchParams({ ...params, semantic: params.semantic === true ? 'true' : undefined })}`,
      { headers: cookie ? { Cookie: cookie } : undefined, credentials: typeof window !== 'undefined' ? 'include' : undefined }
    );
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const header = res.headers.get('X-Semantic-Search-Fallback');
    return {
      results: await res.json(),
      semanticFallback: header === 'not_configured' || header === 'no_matches' ? header : null,
    };
  },
  getModels: async (skip = 0, limit = 50, cookie?: string): Promise<Model[]> => {
    const data = await fetchApi<unknown>(`/models?skip=${skip}&limit=${limit}`, cookie ? { cookie } : undefined);
    return unwrapItems<Model>(data);
  },
  getModel: (id: string, cookie?: string) => fetchApi<Model>(`/models/${id}`, cookie ? { cookie } : undefined),
  getPrompts: async (skip = 0, limit = 50, cookie?: string): Promise<Prompt[]> => {
    const data = await fetchApi<unknown>(`/prompts?skip=${skip}&limit=${limit}`, cookie ? { cookie } : undefined);
    return unwrapItems<Prompt>(data);
  },
  getPrompt: (id: string, cookie?: string) => fetchApi<Prompt>(`/prompts/${id}`, cookie ? { cookie } : undefined),
  getDatasets: async (skip = 0, limit = 50, cookie?: string): Promise<Dataset[]> => {
    const data = await fetchApi<unknown>(`/datasets?skip=${skip}&limit=${limit}`, cookie ? { cookie } : undefined);
    return unwrapItems<Dataset>(data);
  },
  getDataset: (id: string, cookie?: string) => fetchApi<Dataset>(`/datasets/${id}`, cookie ? { cookie } : undefined),
  createModel: (body: {
    name: string;
    description?: string;
    owner?: string;
    license?: string;
    tags?: string[];
    model_card?: Record<string, unknown>;
    initial_version?: { version: string; framework?: string; task?: string; metadata?: Record<string, unknown> };
  }) => fetchApi<Model>('/models', { method: 'POST', body: JSON.stringify(body) }),
  patchModel: (
    id: string,
    body: Partial<{
      description: string;
      owner: string;
      license: string;
      tags: string[];
      model_card: Record<string, unknown>;
      eu_ai_act_risk_category: string | null;
      governance_attestation: Record<string, unknown> | null;
    }>
  ) => fetchApi<Model>(`/models/${id}`, { method: 'PATCH', body: JSON.stringify(body), credentials: 'include' }),
  getArtifact: (id: string, cookie?: string) => fetchApi<Artifact>(`/artifacts/${id}`, cookie ? { cookie } : undefined),
  createArtifact: (body: { name: string; description?: string; owner?: string; type?: string; tags?: string[] }, cookie?: string) =>
    fetchApi<Artifact>('/artifacts', { method: 'POST', body: JSON.stringify(body), ...(cookie ? { cookie } : {}) }),
  getApplication: (id: string, cookie?: string) =>
    fetchApi<Application>(`/applications/${id}`, cookie ? { cookie } : undefined),
  createApplication: (
    body: {
      name: string;
      description?: string;
      owner?: string;
      tags?: string[];
      task?: string;
      framework?: string;
      license?: string;
      status?: string;
      metadata?: Record<string, unknown>;
    },
    cookie?: string
  ) =>
    fetchApi<Application>('/applications', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  patchApplication: (
    id: string,
    body: Partial<{
      description: string;
      owner: string;
      tags: string[];
      task: string;
      framework: string;
      license: string;
      status: string;
      metadata: Record<string, unknown>;
      eu_ai_act_risk_category: string | null;
      governance_attestation: Record<string, unknown> | null;
    }>
  ) =>
    fetchApi<Application>(`/applications/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getTool: (id: string, cookie?: string) => fetchApi<Tool>(`/tools/${id}`, cookie ? { cookie } : undefined),
  createTool: (
    body: {
      name: string;
      description?: string;
      owner?: string;
      type?: string;
      tags?: string[];
      task?: string;
      framework?: string;
      license?: string;
      status?: string;
      metadata?: Record<string, unknown>;
    },
    cookie?: string
  ) =>
    fetchApi<Tool>('/tools', { method: 'POST', body: JSON.stringify(body), ...(cookie ? { cookie } : {}) }),
  patchTool: (
    id: string,
    body: Partial<{
      description: string;
      owner: string;
      type: string;
      tags: string[];
      task: string;
      framework: string;
      license: string;
      status: string;
      metadata: Record<string, unknown>;
      eu_ai_act_risk_category: string | null;
      governance_attestation: Record<string, unknown> | null;
    }>
  ) =>
    fetchApi<Tool>(`/tools/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getArtifactDownloadUrl: (id: string, cookie?: string) =>
    fetchApi<{ url: string }>(`/artifacts/${id}/download-url`, cookie ? { cookie } : undefined),
  getSavedSearches: (cookie?: string) =>
    fetchApi<SavedSearch[]>('/saved-searches', cookie ? { cookie } : undefined),
  createSavedSearch: (body: { name: string; params: Record<string, string> }, cookie?: string) =>
    fetchApi<SavedSearch>('/saved-searches', { method: 'POST', body: JSON.stringify(body), ...(cookie ? { cookie } : {}) }),
  deleteSavedSearch: (id: string) =>
    fetchApi<void>(`/saved-searches/${id}`, { method: 'DELETE', credentials: 'include' }),
  getAnalyticsEvents: (event_type?: string, cookie?: string) =>
    fetchApi<AnalyticsEventCount[]>(
      `/analytics/events${searchParams({ event_type })}`,
      cookie ? { cookie } : undefined
    ),
  getTopAssets: (
    params: { event_type?: string; limit?: number } = {},
    cookie?: string
  ) =>
    fetchApi<AnalyticsTopAsset[]>(
      `/analytics/top-assets${searchParams({
        event_type: params.event_type,
        limit: params.limit,
      })}`,
      cookie ? { cookie } : undefined
    ),
  getModules: async (params: { q?: string; tag?: string; org_scope?: string; project_scope?: string; skip?: number; limit?: number; include_archived?: boolean } = {}, cookie?: string): Promise<ModuleAsset[]> => {
    const data = await fetchApi<unknown>(
      `/modules${searchParams({
        q: params.q,
        tag: params.tag,
        org_scope: params.org_scope,
        project_scope: params.project_scope,
        skip: params.skip,
        limit: params.limit,
        include_archived: params.include_archived,
      })}`,
      cookie ? { cookie } : undefined
    );
    return unwrapItems<ModuleAsset>(data);
  },
  getModule: (id: string, cookie?: string) =>
    fetchApi<ModuleAsset>(`/modules/${id}`, cookie ? { cookie } : undefined),
  createModule: (
    body: {
      name: string;
      description?: string;
      owner?: string;
      tags?: string[];
      org_scope?: string;
      project_scope?: string;
      visibility?: string;
    },
    cookie?: string
  ) =>
    fetchApi<ModuleAsset>('/modules', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  patchModule: (
    id: string,
    body: Partial<{
      name: string;
      description: string;
      owner: string;
      tags: string[];
      org_scope: string;
      project_scope: string;
      visibility: string;
    }>,
  ) =>
    fetchApi<ModuleAsset>(`/modules/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getModuleVersions: (moduleId: string, include_unapproved = false, cookie?: string) =>
    fetchApi<ModuleVersion[]>(
      `/modules/${moduleId}/versions${searchParams({ include_unapproved: include_unapproved ? 'true' : undefined })}`,
      cookie ? { cookie } : undefined
    ),
  publishModuleVersion: (
    moduleId: string,
    body: {
      version: string;
      changelog?: string;
      compatibility?: Record<string, unknown>;
      dependencies?: Record<string, unknown>[];
      sbom_json?: Record<string, unknown> | null;
      signature_b64?: string | null;
      signing_key_id?: string | null;
    },
    cookie?: string
  ) =>
    fetchApi<ModuleVersion>(`/modules/${moduleId}/versions`, {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  verifyModuleVersionSignature: (
    moduleId: string,
    versionId: string,
    body: { public_key_pem: string; algorithm?: string }
  ) =>
    fetchApi<{ valid: boolean; message: string; detail?: string | null }>(
      `/modules/${moduleId}/versions/${versionId}/verify-signature`,
      { method: 'POST', body: JSON.stringify({ algorithm: 'ed25519', ...body }), credentials: 'include' }
    ),
  patchModuleSupplyChain: (
    moduleId: string,
    versionId: string,
    body: {
      sbom_json?: Record<string, unknown> | null;
      signature_b64?: string | null;
      signing_key_id?: string | null;
    },
    cookie?: string
  ) =>
    fetchApi<ModuleVersion>(`/modules/${moduleId}/versions/${versionId}/supply-chain`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  uploadModulePackage: async (moduleId: string, versionId: string, file: File): Promise<ModuleVersion> => {
    const url = `${API_BASE}/modules/${moduleId}/versions/${versionId}/upload`;
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(url, { method: 'POST', body: form, credentials: 'include' });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || `HTTP ${res.status}`);
    }
    return res.json();
  },
  approveModuleVersion: (moduleId: string, versionId: string, cookie?: string) =>
    fetchApi<ModuleVersion>(`/modules/${moduleId}/versions/${versionId}/approve`, {
      method: 'POST',
      ...(cookie ? { cookie } : {}),
    }),
  rejectModuleVersion: (moduleId: string, versionId: string, reason?: string, cookie?: string) =>
    fetchApi<ModuleVersion>(`/modules/${moduleId}/versions/${versionId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
      ...(cookie ? { cookie } : {}),
    }),
  getModuleDownloadUrl: (moduleId: string, versionId: string, cookie?: string) =>
    fetchApi<{ url: string }>(
      `/modules/${moduleId}/versions/${versionId}/download-url`,
      cookie ? { cookie } : undefined
    ),
  getPendingModuleApprovals: (limit = 100, cookie?: string) =>
    fetchApi<PendingModuleApproval[]>(
      `/modules/approvals/pending${searchParams({ limit })}`,
      cookie ? { cookie } : undefined
    ),
  getApiKeys: (cookie?: string) => fetchApi<ApiKeyRead[]>('/auth/api-keys', cookie ? { cookie } : undefined),
  createApiKey: (body: { name?: string }, cookie?: string) =>
    fetchApi<ApiKeyCreated>('/auth/api-keys', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  revokeApiKey: (id: string) =>
    fetchApi<void>(`/auth/api-keys/${id}`, { method: 'DELETE', credentials: 'include' }),
  getAuditEvents: (params: AuditExportFilters = {}, cookie?: string) =>
    fetchApi<AuditEventRead[]>(
      `/audit/events${searchParams({
        action: params.action,
        resource_type: params.resource_type,
        actor_user_id: params.actor_user_id,
        since: params.since,
        until: params.until,
        limit: params.limit,
      })}`,
      cookie ? { cookie } : undefined
    ),
  postAuditPrune: (body: { retention_days: number; max_deleted?: number }) =>
    fetchApi<{ deleted: number; retention_days: number }>('/audit/prune', {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getDiscoveryTrending: (limit = 15, cookie?: string) =>
    fetchApi<SearchResultItem[]>(`/discovery/trending${searchParams({ limit })}`, cookie ? { cookie } : undefined),
  getDiscoveryRecent: (limit = 20, cookie?: string) =>
    fetchApi<SearchResultItem[]>(`/discovery/recent${searchParams({ limit })}`, cookie ? { cookie } : undefined),
  getDiscoveryFeatured: (cookie?: string) =>
    fetchApi<SearchResultItem[]>(`/discovery/featured`, cookie ? { cookie } : undefined),
  getDiscoveryRecommendations: (asset_type: string, asset_id: string, limit = 10, cookie?: string) =>
    fetchApi<SearchResultItem[]>(
      `/discovery/recommendations${searchParams({ asset_type, asset_id, limit })}`,
      cookie ? { cookie } : undefined
    ),
  postDiscoveryAssist: (body: { question: string }) =>
    fetchApi<{ suggested_q: string; note?: string }>('/discovery/assist', {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getLineageGraph: (center_type: string, center_id: string, cookie?: string) =>
    fetchApi<LineageGraph>(
      `/lineage/graph${searchParams({ center_type, center_id })}`,
      cookie ? { cookie } : undefined
    ),
  getBenchmarkPresets: (cookie?: string) =>
    fetchApi<BenchmarkPreset[]>(
      '/evaluations/benchmark-presets',
      cookie ? { cookie } : { credentials: 'include' }
    ),
  createBenchmarkPreset: (
    body: { slug: string; name: string; description?: string | null; preset_config?: Record<string, unknown> | null },
    cookie?: string
  ) =>
    fetchApi<BenchmarkPreset>('/evaluations/benchmark-presets', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : { credentials: 'include' }),
    }),
  getOrgDashboard: (params?: { organization_id?: string }, cookie?: string) =>
    fetchApi<OrgDashboard>(
      `/analytics/org-dashboard${searchParams({
        organization_id: params?.organization_id,
      })}`,
      cookie ? { cookie } : { credentials: 'include' }
    ),
  getExperimentRuns: (skip = 0, limit = 50, cookie?: string) =>
    fetchApi<ExperimentRun[]>(
      `/experiments/runs${searchParams({ skip, limit })}`,
      cookie ? { cookie } : undefined
    ),
  getExperimentRun: (id: string, cookie?: string) =>
    fetchApi<ExperimentRun>(`/experiments/runs/${id}`, cookie ? { cookie } : undefined),
  createExperimentRun: (
    body: {
      name: string;
      status?: string;
      model_id?: string;
      dataset_id?: string;
      project_id?: string;
      organization_id?: string;
      params?: Record<string, unknown>;
      metrics?: Record<string, unknown>;
    },
    cookie?: string
  ) =>
    fetchApi<ExperimentRun>('/experiments/runs', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  patchExperimentRun: (
    id: string,
    body: { status?: string; params?: Record<string, unknown>; metrics?: Record<string, unknown> },
    cookie?: string
  ) =>
    fetchApi<ExperimentRun>(`/experiments/runs/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  getEvaluationRuns: (skip = 0, limit = 50, cookie?: string) =>
    fetchApi<EvaluationRun[]>(
      `/evaluations/runs${searchParams({ skip, limit })}`,
      cookie ? { cookie } : undefined
    ),
  getEvaluationRun: (id: string, cookie?: string) =>
    fetchApi<EvaluationRun>(`/evaluations/runs/${id}`, cookie ? { cookie } : undefined),
  createEvaluationRun: (
    body: {
      name: string;
      benchmark_name?: string;
      model_id?: string;
      dataset_id?: string;
      prompt_id?: string;
      organization_id?: string | null;
      passed?: boolean;
      metrics?: Record<string, unknown>;
      details?: Record<string, unknown>;
    },
    cookie?: string
  ) =>
    fetchApi<EvaluationRun>('/evaluations/runs', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  patchEvaluationRun: (
    id: string,
    body: { passed?: boolean; metrics?: Record<string, unknown>; details?: Record<string, unknown> },
    cookie?: string
  ) =>
    fetchApi<EvaluationRun>(`/evaluations/runs/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : {}),
    }),
  getEnterpriseProjects: (organization_id?: string, cookie?: string) =>
    fetchApi<Project[]>(
      `/enterprise/projects${searchParams({ organization_id })}`,
      cookie ? { cookie } : { credentials: 'include' }
    ),
  createEnterpriseProject: (
    body: { organization_id: string; name: string; slug: string; max_catalog_assets?: number | null },
    cookie?: string
  ) =>
    fetchApi<Project>('/enterprise/projects', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(cookie ? { cookie } : { credentials: 'include' }),
    }),
  patchEnterpriseProject: (
    projectId: string,
    body: { name?: string; slug?: string; max_catalog_assets?: number | null }
  ) =>
    fetchApi<Project>(`/enterprise/projects/${projectId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  deleteEnterpriseProject: (projectId: string) =>
    fetchApi<void>(`/enterprise/projects/${projectId}`, {
      method: 'DELETE',
      credentials: 'include',
    }),
  getEnterpriseProjectMembers: (projectId: string) =>
    fetchApi<ProjectMember[]>(`/enterprise/projects/${projectId}/members`, { credentials: 'include' }),
  addEnterpriseProjectMember: (projectId: string, body: { user_id: string }) =>
    fetchApi<ProjectMember>(`/enterprise/projects/${projectId}/members`, {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  removeEnterpriseProjectMember: (projectId: string, userId: string) =>
    fetchApi<void>(`/enterprise/projects/${projectId}/members/${userId}`, {
      method: 'DELETE',
      credentials: 'include',
    }),
  downloadCompliancePack: async (organizationId?: string | null) => {
    const qs =
      organizationId != null && organizationId !== ''
        ? `?organization_id=${encodeURIComponent(organizationId)}`
        : '';
    const url = `${API_BASE}/export/compliance-pack${qs}`;
    const res = await fetch(url, { method: 'GET', credentials: 'include' });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || `HTTP ${res.status}`);
    }
    const blob = await res.blob();
    const cd = res.headers.get('Content-Disposition');
    let filename = 'compliance-pack.zip';
    if (cd) {
      const m = /filename="([^"]+)"/.exec(cd);
      if (m) filename = m[1];
    }
    return { blob, filename };
  },
  downloadComplianceReportPdf: async (
    report: 'inventory' | 'governance' | 'controls' | 'audit_summary',
    organizationId?: string | null
  ) => {
    const qs = new URLSearchParams({ report });
    if (organizationId != null && organizationId !== '') {
      qs.set('organization_id', organizationId);
    }
    const url = `${API_BASE}/export/compliance-report/pdf?${qs.toString()}`;
    const res = await fetch(url, { method: 'GET', credentials: 'include' });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || `HTTP ${res.status}`);
    }
    const blob = await res.blob();
    const cd = res.headers.get('Content-Disposition');
    let filename = `compliance-report-${report}.pdf`;
    if (cd) {
      const m = /filename="([^"]+)"/.exec(cd);
      if (m) filename = m[1];
    }
    return { blob, filename };
  },
  previewPrompt: (promptId: string, body: { variables?: Record<string, string>; version?: string }) =>
    fetchApi<{ rendered: string; version_used: string }>(`/prompts/${promptId}/preview`, {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getEdition: () => fetchApi<EditionInfo>('/edition'),
  getOrganizations: (cookie?: string) =>
    fetchApi<OrganizationSummary[]>(
      '/enterprise/organizations',
      cookie ? { cookie } : { credentials: 'include' }
    ),
  createOrganization: (body: { name: string; slug: string }) =>
    fetchApi<OrganizationSummary>('/enterprise/organizations', {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  patchEnterpriseOrganization: (
    organizationId: string,
    body: {
      max_catalog_assets?: number | null;
      max_artifact_storage_bytes?: number | null;
      kms_key_reference?: string | null;
      data_processing_region?: string | null;
      dpdp_grievance_contact?: string | null;
      monthly_embedding_budget?: number | null;
      monthly_external_api_budget?: number | null;
    }
  ) =>
    fetchApi<OrganizationSummary>(`/enterprise/organizations/${organizationId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  issueOrganizationScimToken: (organizationId: string) =>
    fetchApi<{ token: string; scim_service_root: string; message?: string }>(
      `/enterprise/organizations/${organizationId}/scim-token`,
      { method: 'POST', credentials: 'include' }
    ),
  revokeOrganizationScimToken: (organizationId: string) =>
    fetchApi<void>(`/enterprise/organizations/${organizationId}/scim-token`, {
      method: 'DELETE',
      credentials: 'include',
    }),
  patchEnterpriseUserOrganization: (userId: string, body: { organization_id: string | null }) =>
    fetchApi<UserRead>(`/enterprise/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getOrgPolicy: (organizationId: string) =>
    fetchApi<OrganizationPolicy>(`/enterprise/organizations/${organizationId}/policy`, { credentials: 'include' }),
  putOrgPolicy: (
    organizationId: string,
    body: {
      allowed_sensitivity_levels?: string[];
      blocked_license_substrings?: string[];
      allow_export_controlled?: boolean;
      catalog_requires_approval?: boolean;
    }
  ) =>
    fetchApi<OrganizationPolicy>(`/enterprise/organizations/${organizationId}/policy`, {
      method: 'PUT',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  getIntegrationSources: (organizationId?: string) =>
    fetchApi<IntegrationSource[]>(
      `/enterprise/integration-sources${searchParams({ organization_id: organizationId })}`,
      { credentials: 'include' }
    ),
  createIntegrationSource: (body: {
    organization_id: string;
    kind: string;
    name: string;
    base_url: string;
    credential_env_var?: string | null;
    extra_config?: Record<string, unknown> | null;
  }) =>
    fetchApi<IntegrationSource>('/enterprise/integration-sources', {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),
  syncIntegrationSource: (sourceId: string) =>
    fetchApi<{ synced?: number; kind?: string; note?: string }>(
      `/enterprise/integration-sources/${sourceId}/sync`,
      { method: 'POST', credentials: 'include' }
    ),
  processIntegrationSchedules: () =>
    fetchApi<{ processed: Array<Record<string, unknown>> }>(
      '/enterprise/integration-sources/process-schedules',
      { method: 'POST', credentials: 'include' }
    ),
  outboundPushModelToMlflow: (sourceId: string, modelId: string) =>
    fetchApi<{
      status: string;
      mlflow_registered_model_name: string;
      hub_model_id: string;
      detail?: string | null;
    }>(`/enterprise/integration-sources/${sourceId}/outbound/mlflow/models/${modelId}`, {
      method: 'POST',
      credentials: 'include',
    }),
  getIntegrationEntries: (sourceId: string, limit = 200) =>
    fetchApi<ExternalCatalogEntry[]>(
      `/enterprise/integration-sources/${sourceId}/entries${searchParams({ limit })}`,
      { credentials: 'include' }
    ),
  downloadAuditCef: async (filters: AuditExportFilters = {}) => {
    const url = `${API_BASE}/audit/export/cef${searchParams({
      limit: filters.limit ?? 5000,
      action: filters.action,
      resource_type: filters.resource_type,
      actor_user_id: filters.actor_user_id,
      since: filters.since,
      until: filters.until,
    })}`;
    const res = await fetch(url, { credentials: 'include' });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || `HTTP ${res.status}`);
    }
    return res.blob();
  },
  downloadAuditPdf: async (filters: AuditExportFilters = {}) => {
    const url = `${API_BASE}/audit/export/pdf${searchParams({
      limit: filters.limit ?? 500,
      action: filters.action,
      resource_type: filters.resource_type,
      actor_user_id: filters.actor_user_id,
      since: filters.since,
      until: filters.until,
    })}`;
    const res = await fetch(url, { credentials: 'include' });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || `HTTP ${res.status}`);
    }
    return res.blob();
  },
  getObservabilityRuntime: () =>
    fetchApi<{
      metrics_enabled: boolean;
      metrics_path: string;
      readiness_path: string;
      alertmanager_webhook_configured?: boolean;
      pagerduty_integration_configured?: boolean;
      edition: string;
    }>('/observability/runtime', { credentials: 'include' }),
  postObservabilityNotificationTest: (body?: { summary?: string; description?: string }) =>
    fetchApi<{
      alertmanager: Record<string, unknown>;
      pagerduty: Record<string, unknown>;
    }>('/observability/notifications/test', {
      method: 'POST',
      body: JSON.stringify(body ?? {}),
      credentials: 'include',
    }),
  getOidcConfig: () =>
    fetchApi<{ enabled: boolean; organization_login_supported?: boolean; sso_button_label?: string }>(
      '/auth/oidc/config'
    ),
  getSamlConfig: () =>
    fetchApi<{ enabled: boolean; organization_login_supported?: boolean }>('/auth/saml/config'),
  downloadModuleExport: async (format: 'json' | 'csv' = 'json', cookie?: string) => {
    const url = `${API_BASE}/export/modules${searchParams({ format })}`;
    const headers: Record<string, string> = {};
    if (cookie) headers['Cookie'] = cookie;
    const res = await fetch(url, { headers, credentials: 'include' });
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || `HTTP ${res.status}`);
    }
    return res.blob();
  },

  // ── Phase 4: Page<T> list helpers ────────────────────────────────────────

  getModelsPage: (skip = 0, limit = 20, params: { q?: string; tag?: string; include_archived?: boolean } = {}, cookie?: string) =>
    fetchPage<Model>(`/models${searchParams({ skip, limit, ...params })}`, cookie),

  getPromptsPage: (skip = 0, limit = 20, params: { q?: string; tag?: string; include_archived?: boolean } = {}, cookie?: string) =>
    fetchPage<Prompt>(`/prompts${searchParams({ skip, limit, ...params })}`, cookie),

  getDatasetsPage: (skip = 0, limit = 20, params: { q?: string; tag?: string; include_archived?: boolean } = {}, cookie?: string) =>
    fetchPage<Dataset>(`/datasets${searchParams({ skip, limit, ...params })}`, cookie),

  getApplicationsPage: (skip = 0, limit = 20, params: { q?: string; tag?: string; include_archived?: boolean } = {}, cookie?: string) =>
    fetchPage<Application>(`/applications${searchParams({ skip, limit, ...params })}`, cookie),

  getToolsPage: (skip = 0, limit = 20, params: { q?: string; tag?: string; include_archived?: boolean } = {}, cookie?: string) =>
    fetchPage<Tool>(`/tools${searchParams({ skip, limit, ...params })}`, cookie),

  getArtifactsPage: (skip = 0, limit = 20, params: { q?: string; tag?: string; include_archived?: boolean } = {}, cookie?: string) =>
    fetchPage<Artifact>(`/artifacts${searchParams({ skip, limit, ...params })}`, cookie),

  getModulesPage: (skip = 0, limit = 20, params: { q?: string; tag?: string; include_archived?: boolean } = {}, cookie?: string) =>
    fetchPage<ModuleAsset>(`/modules${searchParams({ skip, limit, ...params })}`, cookie),

  // ── Phase 4: create prompt / dataset ─────────────────────────────────────

  createPrompt: (body: { name: string; description?: string; owner?: string; tags?: string[]; initial_version?: { version: string; template: string; variables?: string[]; metadata?: Record<string, unknown> } }, cookie?: string) =>
    fetchApi<Prompt>('/prompts', { method: 'POST', body: JSON.stringify(body), ...(cookie ? { cookie } : {}) }),

  patchPrompt: (id: string, body: Partial<{ description: string; owner: string; tags: string[] }>) =>
    fetchApi<Prompt>(`/prompts/${id}`, { method: 'PATCH', body: JSON.stringify(body), credentials: 'include' }),

  createDataset: (body: { name: string; description?: string; owner?: string; tags?: string[]; initial_version?: { version: string; type?: string; format?: string; metadata?: Record<string, unknown> } }, cookie?: string) =>
    fetchApi<Dataset>('/datasets', { method: 'POST', body: JSON.stringify(body), ...(cookie ? { cookie } : {}) }),

  patchDataset: (id: string, body: Partial<{ description: string; owner: string; tags: string[] }>) =>
    fetchApi<Dataset>(`/datasets/${id}`, { method: 'PATCH', body: JSON.stringify(body), credentials: 'include' }),

  patchArtifact: (id: string, body: Partial<{ description: string; owner: string; tags: string[]; type_: string }>) =>
    fetchApi<Artifact>(`/artifacts/${id}`, { method: 'PATCH', body: JSON.stringify(body), credentials: 'include' }),

  // ── Phase 4: archive / restore / purge ───────────────────────────────────

  archiveAsset: (assetType: string, id: string) =>
    fetchApi<void>(`/${assetType}/${id}`, { method: 'DELETE', credentials: 'include' }),

  restoreAsset: (assetType: string, id: string) =>
    fetchApi<void>(`/${assetType}/${id}/restore`, { method: 'POST', credentials: 'include' }),

  purgeAsset: (assetType: string, id: string) =>
    fetchApi<void>(`/${assetType}/${id}/purge`, { method: 'DELETE', credentials: 'include' }),

  getArchivedAssets: (cookie?: string) =>
    fetchApi<{
      models: Model[];
      datasets: Dataset[];
      prompts: Prompt[];
      applications: Application[];
      tools: Tool[];
      artifacts: Artifact[];
      modules?: ModuleAsset[];
    }>(
      '/admin/archived',
      cookie ? { cookie } : { credentials: 'include' }
    ),

  // ── Phase 4: versions CRUD ────────────────────────────────────────────────

  createModelVersion: (modelId: string, body: { version: string; framework?: string; task?: string; metadata?: Record<string, unknown> }) =>
    fetchApi<ModelVersion>(`/models/${modelId}/versions`, { method: 'POST', body: JSON.stringify(body), credentials: 'include' }),

  createDatasetVersion: (datasetId: string, body: { version: string; type?: string; format?: string; storage_path?: string; metadata?: Record<string, unknown> }) =>
    fetchApi<DatasetVersion>(`/datasets/${datasetId}/versions`, { method: 'POST', body: JSON.stringify(body), credentials: 'include' }),

  createPromptVersion: (promptId: string, body: { version: string; template: string; variables?: string[]; metadata?: Record<string, unknown> }) =>
    fetchApi<PromptVersion>(`/prompts/${promptId}/versions`, { method: 'POST', body: JSON.stringify(body), credentials: 'include' }),

  createApplicationVersion: (
    applicationId: string,
    body: { version: string; changelog?: string; deployment_environment?: string; metadata?: Record<string, unknown> },
  ) =>
    fetchApi<ApplicationVersion>(`/applications/${applicationId}/versions`, {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),

  createToolVersion: (
    toolId: string,
    body: { version: string; changelog?: string; deployment_environment?: string; metadata?: Record<string, unknown> },
  ) =>
    fetchApi<ToolVersion>(`/tools/${toolId}/versions`, {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),

  createArtifactVersion: (
    artifactId: string,
    body: { version: string; changelog?: string; metadata?: Record<string, unknown> },
  ) =>
    fetchApi<ArtifactVersion>(`/artifacts/${artifactId}/versions`, {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),

  /** Alias for publishModuleVersion — used by AddVersionDialog / ModuleActions. */
  createModuleVersion: (
    moduleId: string,
    body: {
      version: string;
      changelog?: string;
      compatibility?: Record<string, unknown>;
      dependencies?: Record<string, unknown>[];
    },
  ) =>
    fetchApi<ModuleVersion>(`/modules/${moduleId}/versions`, {
      method: 'POST',
      body: JSON.stringify(body),
      credentials: 'include',
    }),

  deleteModelVersion: (modelId: string, versionId: string) =>
    fetchApi<void>(`/models/${modelId}/versions/${versionId}`, { method: 'DELETE', credentials: 'include' }),

  deleteDatasetVersion: (datasetId: string, versionId: string) =>
    fetchApi<void>(`/datasets/${datasetId}/versions/${versionId}`, { method: 'DELETE', credentials: 'include' }),

  deletePromptVersion: (promptId: string, versionId: string) =>
    fetchApi<void>(`/prompts/${promptId}/versions/${versionId}`, { method: 'DELETE', credentials: 'include' }),

  deleteApplicationVersion: (applicationId: string, versionId: string) =>
    fetchApi<void>(`/applications/${applicationId}/versions/${versionId}`, {
      method: 'DELETE',
      credentials: 'include',
    }),

  deleteToolVersion: (toolId: string, versionId: string) =>
    fetchApi<void>(`/tools/${toolId}/versions/${versionId}`, { method: 'DELETE', credentials: 'include' }),

  deleteArtifactVersion: (artifactId: string, versionId: string) =>
    fetchApi<void>(`/artifacts/${artifactId}/versions/${versionId}`, {
      method: 'DELETE',
      credentials: 'include',
    }),

  deleteModuleVersion: (moduleId: string, versionId: string) =>
    fetchApi<void>(`/modules/${moduleId}/versions/${versionId}`, { method: 'DELETE', credentials: 'include' }),

  setVersionLifecycle: (
    assetType: CatalogAssetType,
    assetId: string,
    versionId: string,
    status: string,
  ) =>
    fetchApi<ContentBlockFields & { id: string; version: string }>(
      `/${assetType}/${assetId}/versions/${versionId}/lifecycle`,
      { method: 'POST', body: JSON.stringify({ status }), credentials: 'include' },
    ),

  attachVersionExternalUri: (
    assetType: CatalogAssetType,
    assetId: string,
    versionId: string,
    uri: string,
    replace = true,
  ) =>
    fetchApi<ContentBlockFields & { id: string; version: string }>(
      `/${assetType}/${assetId}/versions/${versionId}/content/external-uri?replace=${replace ? 'true' : 'false'}`,
      { method: 'POST', body: JSON.stringify({ uri }), credentials: 'include' },
    ),

  attachVersionEndpoint: (
    assetType: CatalogAssetType,
    assetId: string,
    versionId: string,
    url: string,
    environment?: string,
    replace = true,
  ) =>
    fetchApi<ContentBlockFields & { id: string; version: string; deployment_environment?: string | null }>(
      `/${assetType}/${assetId}/versions/${versionId}/content/endpoint?replace=${replace ? 'true' : 'false'}`,
      {
        method: 'POST',
        body: JSON.stringify({ url, environment: environment || undefined }),
        credentials: 'include',
      },
    ),

  attachVersionArtifactRef: (
    assetType: CatalogAssetType,
    assetId: string,
    versionId: string,
    artifactId: string,
    replace = true,
  ) =>
    fetchApi<ContentBlockFields & { id: string; version: string }>(
      `/${assetType}/${assetId}/versions/${versionId}/content/artifact-ref?replace=${replace ? 'true' : 'false'}`,
      { method: 'POST', body: JSON.stringify({ artifact_id: artifactId }), credentials: 'include' },
    ),

  attachVersionInline: (
    assetType: CatalogAssetType,
    assetId: string,
    versionId: string,
    text: string,
    replace = true,
  ) =>
    fetchApi<ContentBlockFields & { id: string; version: string }>(
      `/${assetType}/${assetId}/versions/${versionId}/content/inline?replace=${replace ? 'true' : 'false'}`,
      { method: 'POST', body: JSON.stringify({ text }), credentials: 'include' },
    ),

  uploadVersionContent: async (
    assetType: CatalogAssetType,
    assetId: string,
    versionId: string,
    file: File,
    replace = true,
  ): Promise<ContentBlockFields & { id: string; version: string }> => {
    const form = new FormData();
    form.append('file', file);
    const url = `${API_BASE}/${assetType}/${assetId}/versions/${versionId}/content/upload?replace=${replace ? 'true' : 'false'}`;
    const res = await fetch(url, { method: 'POST', body: form, credentials: 'include' });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
    return res.json();
  },

  detachVersionContent: (assetType: CatalogAssetType, assetId: string, versionId: string) =>
    fetchApi<void>(`/${assetType}/${assetId}/versions/${versionId}/content`, {
      method: 'DELETE',
      credentials: 'include',
    }),

  verifyVersionContent: (assetType: CatalogAssetType, assetId: string, versionId: string) =>
    fetchApi<ContentVerifyResult>(
      `/${assetType}/${assetId}/versions/${versionId}/content/verify`,
      { method: 'POST', credentials: 'include' },
    ),

  getVersionContentDownloadUrl: (assetType: CatalogAssetType, assetId: string, versionId: string) =>
    fetchApi<{ url: string }>(
      `/${assetType}/${assetId}/versions/${versionId}/content/download-url`,
      { credentials: 'include' },
    ),

  /**
   * UI download path: same-origin streaming GET.
   * Probes with Range bytes=0-0 so auth/404 errors surface without buffering
   * the object (~100 MB) into a blob; the caller then navigates to `url` so the
   * browser streams to disk. Prefer getVersionContentDownloadUrl for large
   * programmatic transfers that must not proxy through the API (when the
   * object-store hostname is reachable from the client).
   */
  streamVersionContentDownload: async (
    assetType: CatalogAssetType,
    assetId: string,
    versionId: string,
  ): Promise<{ url: string; filename: string | null }> => {
    const path = `/${assetType}/${assetId}/versions/${versionId}/content/download`;
    const url = `${API_BASE}${path}`;
    const probe = await fetch(url, {
      credentials: 'include',
      headers: { Range: 'bytes=0-0' },
    });
    if (!probe.ok && probe.status !== 206) {
      const text = await probe.text();
      let message = text || `HTTP ${probe.status}`;
      try {
        const body = JSON.parse(text) as { detail?: unknown };
        const d = body.detail;
        if (typeof d === 'string') message = d;
        else if (d && typeof d === 'object' && !Array.isArray(d)) {
          const obj = d as { message?: unknown; detail?: unknown; code?: unknown };
          if (typeof obj.detail === 'string' && obj.detail.trim()) message = obj.detail;
          else if (typeof obj.message === 'string' && obj.message.trim()) message = obj.message;
          else if (typeof obj.code === 'string' && obj.code.trim()) message = obj.code;
        }
      } catch {
        // keep raw body
      }
      throw new Error(message);
    }
    let filename: string | null = null;
    const cd = probe.headers.get('Content-Disposition');
    if (cd) {
      const m = /filename="([^"]+)"/.exec(cd);
      if (m) filename = m[1];
    }
    try {
      await probe.body?.cancel();
    } catch {
      // ignore cancel errors on completed/aborted streams
    }
    return { url, filename };
  },
};
