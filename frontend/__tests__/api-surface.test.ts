/**
 * Phase 4 exit: every method on `api` must have a production caller.
 *
 * Scans `frontend/lib/api.ts` for `export const api = { … }` keys, then greps
 * `frontend/app` and `frontend/components` for `api.<name>` (and optional
 * destructuring). Test files do not count as callers.
 *
 * Intentional exceptions go in `API_SURFACE_ALLOWLIST` with a written justification.
 */
import fs from 'fs';
import path from 'path';

const FRONTEND_ROOT = path.join(__dirname, '..');
const API_FILE = path.join(FRONTEND_ROOT, 'lib', 'api.ts');
const SCAN_DIRS = [
  path.join(FRONTEND_ROOT, 'app'),
  path.join(FRONTEND_ROOT, 'components'),
];

/**
 * Methods that may temporarily lack a UI caller.
 * Each entry MUST include a non-empty justification reviewed in PR.
 */
export const API_SURFACE_ALLOWLIST: ReadonlyArray<{
  method: string;
  justification: string;
}> = [
  ...[
    'addEnterpriseProjectMember',
    'createEnterpriseProject',
    'createIntegrationSource',
    'createOrganization',
    'deleteEnterpriseProject',
    'downloadCompliancePack',
    'downloadComplianceReportPdf',
    'getEnterpriseProjectMembers',
    'getIntegrationEntries',
    'getOrgPolicy',
    'issueOrganizationScimToken',
    'listUsers',
    'patchEnterpriseOrganization',
    'patchEnterpriseProject',
    'patchEnterpriseUserOrganization',
    'processIntegrationSchedules',
    'putOrgPolicy',
    'registerUser',
    'removeEnterpriseProjectMember',
    'revokeOrganizationScimToken',
    'syncIntegrationSource',
  ].map((method) => ({
    method,
    justification:
      'Stable client seam retained for a clear Community edition refusal; no Commercial UI ships here.',
  })),
];

function extractApiMethodNames(source: string): string[] {
  const start = source.indexOf('export const api = {');
  if (start < 0) {
    throw new Error('Could not find `export const api = {` in lib/api.ts');
  }
  // Match top-level keys of the form `  name:` or `  name (` for methods.
  const body = source.slice(start);
  const names = new Set<string>();
  const re = /^\s{2}([a-zA-Z][a-zA-Z0-9_]*)\s*[:(]/gm;
  let m: RegExpExecArray | null;
  while ((m = re.exec(body)) !== null) {
    names.add(m[1]);
  }
  // Stop if we somehow matched type aliases outside the object — require plausible size.
  if (names.size < 20) {
    throw new Error(`Parsed only ${names.size} api methods; parser likely broken`);
  }
  return [...names].sort();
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

function countCallSites(method: string, files: string[]): number {
  // Allow whitespace/newlines between `api` and `.method` (common with chained .then).
  const patterns = [
    new RegExp(`\\bapi\\s*\\.\\s*${method}\\b`),
    new RegExp(`\\{\\s*[^}]*\\b${method}\\b[^}]*\\}\\s*=\\s*api\\b`),
  ];
  let count = 0;
  for (const file of files) {
    const text = fs.readFileSync(file, 'utf8');
    if (path.resolve(file) === path.resolve(API_FILE)) continue;
    for (const re of patterns) {
      if (re.test(text)) {
        count += 1;
        break;
      }
    }
  }
  return count;
}

describe('api surface coverage', () => {
  const source = fs.readFileSync(API_FILE, 'utf8');
  const methods = extractApiMethodNames(source);
  const files = SCAN_DIRS.flatMap(listSourceFiles);
  const allowByName = new Map(
    API_SURFACE_ALLOWLIST.map((e) => {
      if (!e.justification || !e.justification.trim()) {
        throw new Error(`Allowlist entry for ${e.method} lacks a written justification`);
      }
      return [e.method, e.justification.trim()] as const;
    }),
  );

  it('parses a non-trivial set of api methods', () => {
    expect(methods.length).toBeGreaterThan(40);
  });

  it('every allowlisted method still exists on api', () => {
    for (const name of allowByName.keys()) {
      expect(methods).toContain(name);
    }
  });

  it('has zero unjustified orphans', () => {
    const orphans: string[] = [];
    const allowlistedUnused: string[] = [];

    for (const method of methods) {
      const callers = countCallSites(method, files);
      if (callers > 0) continue;
      if (allowByName.has(method)) {
        allowlistedUnused.push(`${method} — ${allowByName.get(method)}`);
        continue;
      }
      orphans.push(method);
    }

    if (allowlistedUnused.length) {
      // Visible in CI output when allowlist is in use.
      // eslint-disable-next-line no-console
      console.log('Allowlisted api methods without callers:\n' + allowlistedUnused.map((s) => `  · ${s}`).join('\n'));
    }

    if (orphans.length) {
      throw new Error(
        `Unjustified api orphans (no caller in app/ or components/):\n` +
          orphans.map((n) => `  · ${n}`).join('\n') +
          `\nWire each method from a page/component, or add it to API_SURFACE_ALLOWLIST with a justification.`,
      );
    }
  });
});
