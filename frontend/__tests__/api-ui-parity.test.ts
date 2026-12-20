/**
 * API-to-UI parity gate: factory routes from _asset_router.py must have a named
 * client in lib/api.ts and at least one production caller. Exemptions are
 * explicit and stale entries fail the build.
 */
import fs from 'fs';
import path from 'path';

const FRONTEND_ROOT = path.join(__dirname, '..');
const REPO_ROOT = path.join(FRONTEND_ROOT, '..');
const ASSET_ROUTER = path.join(REPO_ROOT, 'backend', 'app', 'api', '_asset_router.py');
const API_TS = path.join(FRONTEND_ROOT, 'lib', 'api.ts');
const EXEMPTIONS_FILE = path.join(__dirname, 'api-ui-parity-exemptions.txt');
const CALLER_ROOTS = [
  path.join(FRONTEND_ROOT, 'app'),
  path.join(FRONTEND_ROOT, 'components'),
];

const LANDMARK_HANDLERS = ['purge_asset', 'content_detach', 'content_download_stream'] as const;

/** Single source of truth — expected client for each factory route pattern. */
export const ROUTE_CLIENT_MAP: Record<
  string,
  { client: string; fullCoverage?: () => boolean }
> = {
  'GET /': { client: 'getModelsPage' },
  'POST /': { client: 'createModel' },
  'GET /{asset_id}': { client: 'getModel' },
  'PATCH /{asset_id}': { client: 'patchModel' },
  'DELETE /{asset_id}': { client: 'archiveAsset' },
  'POST /{asset_id}/restore': { client: 'restoreAsset', fullCoverage: restoreUiCoversAllTypes },
  'DELETE /{asset_id}/purge': { client: 'purgeAsset', fullCoverage: adminArchivedListReachable },
  'PATCH /{asset_id}/versions/{version_id}': { client: 'patchAssetVersion' },
  'GET /{asset_id}/versions': { client: 'getModuleVersions' },
  'POST /{asset_id}/versions': { client: 'createModelVersion' },
  'GET /{asset_id}/versions/{version_id}': { client: 'getModel' },
  'DELETE /{asset_id}/versions/{version_id}': {
    client: 'deleteModelVersion',
    fullCoverage: deleteVersionCoversAllTypes,
  },
  'POST /{asset_id}/versions/{version_id}/lifecycle': { client: 'setVersionLifecycle' },
  'POST /{asset_id}/versions/{version_id}/content/external-uri': { client: 'attachVersionExternalUri' },
  'POST /{asset_id}/versions/{version_id}/content/endpoint': { client: 'attachVersionEndpoint' },
  'POST /{asset_id}/versions/{version_id}/content/artifact-ref': { client: 'attachVersionArtifactRef' },
  'POST /{asset_id}/versions/{version_id}/content/inline': { client: 'attachVersionInline' },
  'POST /{asset_id}/versions/{version_id}/content/upload': { client: 'uploadVersionContent' },
  'POST /{asset_id}/versions/{version_id}/content/presign-upload': { client: 'presignVersionContentUpload' },
  'POST /{asset_id}/versions/{version_id}/content/commit': { client: 'commitVersionContent' },
  'GET /{asset_id}/versions/{version_id}/content/download-url': {
    client: 'getVersionContentDownloadUrl',
    fullCoverage: downloadUrlCoversAllTypes,
  },
  'GET /{asset_id}/versions/{version_id}/content/download': { client: 'streamVersionContentDownload' },
  'POST /{asset_id}/versions/{version_id}/content/verify': { client: 'verifyVersionContent' },
  'DELETE /{asset_id}/versions/{version_id}/content': { client: 'detachVersionContent' },
};

type ExtractedRoute = { method: string; path: string; handler: string };

function routeKey(method: string, routePath: string): string {
  return `${method} ${routePath === '' ? '/' : routePath}`;
}

function singularCatalogueType(type: string): string {
  if (type === 'datasets') return 'Dataset';
  if (type === 'prompts') return 'Prompt';
  if (type === 'applications') return 'Application';
  if (type === 'tools') return 'Tool';
  if (type === 'artifacts') return 'Artifact';
  if (type === 'modules') return 'Module';
  return 'Model';
}

function listSourceFiles(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  const out: string[] = [];
  const stack = [dir];
  while (stack.length) {
    const cur = stack.pop()!;
    for (const ent of fs.readdirSync(cur, { withFileTypes: true })) {
      const full = path.join(cur, ent.name);
      if (ent.isDirectory()) {
        if (ent.name === 'node_modules' || ent.name === '__tests__' || ent.name === '.next') continue;
        stack.push(full);
      } else if (/\.(tsx?|jsx?)$/.test(ent.name) && !ent.name.endsWith('.d.ts')) {
        out.push(full);
      }
    }
  }
  return out;
}

function readCallerTree(): string {
  return CALLER_ROOTS.flatMap((root) => listSourceFiles(root)).map((f) => fs.readFileSync(f, 'utf8')).join('\n');
}

function callerFilesFor(clientName: string): string[] {
  const re = new RegExp(`api\\.${clientName}\\b`);
  return CALLER_ROOTS.flatMap((root) => listSourceFiles(root)).filter((f) => re.test(fs.readFileSync(f, 'utf8')));
}

function hasClient(clientName: string, apiSource: string): boolean {
  return new RegExp(`\\b${clientName}\\s*:`).test(apiSource)
    || new RegExp(`\\b${clientName}\\s*\\(`).test(apiSource);
}

function hasCaller(clientName: string, callerTree: string): boolean {
  return new RegExp(`api\\.${clientName}\\b`).test(callerTree);
}

function restoreUiCoversAllTypes(): boolean {
  const types = ['models', 'datasets', 'prompts', 'applications', 'tools', 'artifacts', 'modules'];
  return types.every((type) => {
    const actionsPath = path.join(
      FRONTEND_ROOT,
      'app',
      '(dashboard)',
      type,
      '[id]',
      `${singularCatalogueType(type)}Actions.tsx`,
    );
    if (!fs.existsSync(actionsPath)) return false;
    const src = fs.readFileSync(actionsPath, 'utf8');
    return /\bRestoreBanner\b/.test(src) || /\brestoreAsset\b/.test(src);
  });
}

function readBackendApiPySources(): string {
  const apiDir = path.join(REPO_ROOT, 'backend', 'app', 'api');
  if (!fs.existsSync(apiDir)) return '';
  const out: string[] = [];
  const stack = [apiDir];
  while (stack.length) {
    const cur = stack.pop()!;
    for (const ent of fs.readdirSync(cur, { withFileTypes: true })) {
      const full = path.join(cur, ent.name);
      if (ent.isDirectory()) {
        if (ent.name === '__pycache__') continue;
        stack.push(full);
      } else if (ent.name.endsWith('.py')) {
        out.push(full);
      }
    }
  }
  return out.map((f) => fs.readFileSync(f, 'utf8')).join('\n');
}

function adminArchivedListReachable(): boolean {
  const blob = readBackendApiPySources();
  return /["']\/admin\/archived["']/.test(blob) || /admin\/archived/.test(blob);
}

function deleteVersionCoversAllTypes(): boolean {
  const extra = [
    'deleteApplicationVersion',
    'deleteToolVersion',
    'deleteArtifactVersion',
    'deleteModuleVersion',
  ];
  const apiSource = fs.readFileSync(API_TS, 'utf8');
  const callerTree = readCallerTree();
  return extra.every((name) => hasClient(name, apiSource) && hasCaller(name, callerTree));
}

function downloadUrlCoversAllTypes(): boolean {
  const types = ['models', 'datasets', 'prompts', 'applications', 'tools', 'artifacts', 'modules'];
  const files = callerFilesFor('getVersionContentDownloadUrl');
  return types.every((type) => files.some((f) => f.includes(`${path.sep}${type}${path.sep}`)));
}

function extractRoutes(source: string): ExtractedRoute[] {
  const lines = source.split('\n');
  const routes: ExtractedRoute[] = [];

  for (let i = 0; i < lines.length; i++) {
    const methodMatch = lines[i].match(/@router\.(get|post|patch|put|delete)\s*\(/);
    if (!methodMatch) continue;

    const method = methodMatch[1].toUpperCase();
    let routePath = '';
    for (let j = i; j < Math.min(i + 10, lines.length); j++) {
      const pathMatch = lines[j].match(/["']([^"']*)["']/);
      if (!pathMatch) continue;
      const candidate = pathMatch[1];
      if (j === i && candidate.includes('.')) continue;
      if (candidate === '' || candidate.startsWith('/')) {
        routePath = candidate;
        break;
      }
    }

    let handler = '';
    for (let j = i + 1; j < Math.min(i + 20, lines.length); j++) {
      const handlerMatch = lines[j].match(/async def (\w+)\s*\(/);
      if (handlerMatch) {
        handler = handlerMatch[1];
        break;
      }
    }
    if (!handler) {
      throw new Error(`Could not find handler for route decorator at line ${i + 1}`);
    }
    routes.push({ method, path: routePath, handler });
  }

  return routes;
}

const _EXEMPT_RE = /^(.+?)\s*\|\s*(.+)$/;

function loadExemptions(filePath: string): Map<string, string> {
  const out = new Map<string, string>();
  for (const raw of fs.readFileSync(filePath, 'utf8').split('\n')) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) continue;
    const m = _EXEMPT_RE.exec(line);
    if (!m) {
      throw new Error(`bad exemption line in ${filePath}: ${raw}`);
    }
    const key = m[1].trim();
    const reason = m[2].trim();
    if (!reason) {
      throw new Error(`exemption ${key} has empty reason in ${filePath}`);
    }
    if (out.has(key)) {
      throw new Error(`duplicate exemption ${key} in ${filePath}`);
    }
    out.set(key, reason);
  }
  return out;
}

type RouteStatus = {
  clientPresent: boolean;
  callerPresent: boolean;
  coverageOk: boolean;
  coverageApplicable: boolean;
  passes: boolean;
};

function evaluateRoute(
  key: string,
  apiSource: string,
  callerTree: string,
): RouteStatus {
  const spec = ROUTE_CLIENT_MAP[key];
  if (!spec) {
    return {
      clientPresent: false,
      callerPresent: false,
      coverageOk: false,
      coverageApplicable: false,
      passes: false,
    };
  }
  const clientPresent = hasClient(spec.client, apiSource);
  const callerPresent = clientPresent && hasCaller(spec.client, callerTree);
  const coverageApplicable = Boolean(spec.fullCoverage);
  const coverageOk = coverageApplicable ? spec.fullCoverage!() : true;
  const passes = clientPresent && callerPresent && coverageOk;
  return { clientPresent, callerPresent, coverageOk, coverageApplicable, passes };
}

describe('API-to-UI parity gate', () => {
  it('extracts factory routes and enforces client + caller coverage', () => {
    const routerSource = fs.readFileSync(ASSET_ROUTER, 'utf8');
    const apiSource = fs.readFileSync(API_TS, 'utf8');
    const callerTree = readCallerTree();
    const extracted = extractRoutes(routerSource);
    const keys = extracted.map((r) => routeKey(r.method, r.path));

    expect(extracted.length).toBeGreaterThanOrEqual(24);
    for (const landmark of LANDMARK_HANDLERS) {
      expect(extracted.some((r) => r.handler === landmark)).toBe(true);
    }

    const extractedSet = new Set(keys);
    const mapSet = new Set(Object.keys(ROUTE_CLIENT_MAP));
    const missingFromMap = keys.filter((k) => !mapSet.has(k));
    const extraInMap = [...mapSet].filter((k) => !extractedSet.has(k));
    if (missingFromMap.length || extraInMap.length) {
      throw new Error(
        `ROUTE_CLIENT_MAP drift:\n` +
          (missingFromMap.length ? `  missing from map: ${missingFromMap.join(', ')}\n` : '') +
          (extraInMap.length ? `  extra in map: ${extraInMap.join(', ')}` : ''),
      );
    }

    const exemptions = loadExemptions(EXEMPTIONS_FILE);
    const matrix: Record<string, RouteStatus> = {};
    const failures: string[] = [];
    const staleExemptions: string[] = [];

    for (const key of keys) {
      const status = evaluateRoute(key, apiSource, callerTree);
      matrix[key] = status;
      if (exemptions.has(key)) {
        if (status.passes) {
          staleExemptions.push(key);
        }
        continue;
      }
      if (!status.passes) {
        const spec = ROUTE_CLIENT_MAP[key];
        const parts: string[] = [];
        if (!status.clientPresent) parts.push(`client ${spec.client} missing in lib/api.ts`);
        if (status.clientPresent && !status.callerPresent) {
          parts.push(`client ${spec.client} has no caller under app/ or components/`);
        }
        if (status.clientPresent && status.callerPresent && !status.coverageOk) {
          parts.push('full UI coverage check failed');
        }
        failures.push(`${key}: ${parts.join('; ')}`);
      }
    }

    for (const [key] of exemptions) {
      if (!extractedSet.has(key)) {
        throw new Error(`exemption ${key} does not match any extracted factory route`);
      }
    }

    const header = ['route', 'client', 'caller', 'coverage'].join('\t');
    const rows = keys.map((key) => {
      const s = matrix[key];
      const exempt = exemptions.has(key) ? ' (exempt)' : '';
      const coverageCell = s.coverageApplicable
        ? (s.coverageOk ? 'Y' : '-')
        : (s.clientPresent ? 'n/a' : '-');
      return [
        key + exempt,
        s.clientPresent ? 'Y' : '-',
        s.callerPresent ? 'Y' : '-',
        coverageCell,
      ].join('\t');
    });
    // eslint-disable-next-line no-console
    console.log(
      [
        `API-to-UI parity matrix (${extracted.length} factory routes; Y=present/pass, -=missing/fail):`,
        header,
        ...rows,
      ].join('\n'),
    );

    if (staleExemptions.length) {
      throw new Error(
        `Stale exemptions (${staleExemptions.length}) — route now passes; delete from api-ui-parity-exemptions.txt:\n` +
          staleExemptions.map((k) => `  · ${k}`).join('\n'),
      );
    }

    if (failures.length) {
      throw new Error(
        `API-to-UI parity gaps (${failures.length}):\n` +
          failures.map((f) => `  · ${f}`).join('\n') +
          `\nAdd a temporary exemption only with a stated reason and TODO reference, or wire the client and caller.`,
      );
    }
  });
});
