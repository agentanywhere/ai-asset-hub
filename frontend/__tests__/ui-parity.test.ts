/**
 * UI parity gate: one ASSET_TYPES list, five columns, every type every column.
 *
 * A matrix derived from a single list cannot omit a failing row. This test
 * fails by naming any type missing ListClient, Pagination, Actions,
 * VersionTable, or a content editor (ContentBlockEditor | ModelCardEditor).
 */
import fs from 'fs';
import path from 'path';

const FRONTEND_ROOT = path.join(__dirname, '..');
const DASHBOARD = path.join(FRONTEND_ROOT, 'app', '(dashboard)');

/** Single source of truth — seven catalogue types. */
export const ASSET_TYPES = [
  'models',
  'datasets',
  'prompts',
  'applications',
  'tools',
  'artifacts',
  'modules',
] as const;

export type AssetType = (typeof ASSET_TYPES)[number];

const COLUMNS = [
  'ListClient',
  'Pagination',
  'Actions',
  'VersionTable',
  'ContentEditor',
] as const;

type Column = (typeof COLUMNS)[number];

function singular(type: AssetType): string {
  if (type === 'datasets') return 'Dataset';
  if (type === 'prompts') return 'Prompt';
  if (type === 'applications') return 'Application';
  if (type === 'tools') return 'Tool';
  if (type === 'artifacts') return 'Artifact';
  if (type === 'modules') return 'Module';
  return 'Model';
}

function listClientName(type: AssetType): string {
  const s = singular(type);
  // models → ModelsListClient; modules → ModulesListClient
  if (type === 'models' || type === 'modules' || type === 'datasets' || type === 'prompts'
    || type === 'applications' || type === 'tools' || type === 'artifacts') {
    return `${s}sListClient`;
  }
  return `${s}ListClient`;
}

function actionsName(type: AssetType): string {
  return `${singular(type)}Actions`;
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

function readTree(type: AssetType): string {
  const dir = path.join(DASHBOARD, type);
  return listSourceFiles(dir).map((f) => fs.readFileSync(f, 'utf8')).join('\n');
}

function fileExists(relParts: string[]): boolean {
  return fs.existsSync(path.join(DASHBOARD, ...relParts));
}

function checkColumn(type: AssetType, column: Column, tree: string): boolean {
  switch (column) {
    case 'ListClient': {
      const name = listClientName(type);
      return fileExists([type, `${name}.tsx`]) || new RegExp(`function ${name}\\b|export function ${name}\\b`).test(tree);
    }
    case 'Pagination':
      return /\bPagination\b/.test(tree);
    case 'Actions': {
      const name = actionsName(type);
      return (
        fileExists([type, '[id]', `${name}.tsx`])
        || new RegExp(`function ${name}\\b|export function ${name}\\b`).test(tree)
      );
    }
    case 'VersionTable':
      return /\bVersionTable\b/.test(tree);
    case 'ContentEditor':
      return /\bContentBlockEditor\b|\bModelCardEditor\b/.test(tree);
    default:
      return false;
  }
}

describe('UI parity matrix', () => {
  it('covers exactly seven asset types', () => {
    expect(ASSET_TYPES).toHaveLength(7);
  });

  it('asserts every type against every column (fails naming misses)', () => {
    const misses: string[] = [];
    const matrix: Record<string, Record<Column, 'Y' | '-'>> = {};

    for (const type of ASSET_TYPES) {
      const tree = readTree(type);
      matrix[type] = {} as Record<Column, 'Y' | '-'>;
      for (const column of COLUMNS) {
        const ok = checkColumn(type, column, tree);
        matrix[type][column] = ok ? 'Y' : '-';
        if (!ok) misses.push(`${type}.${column}`);
      }
    }

    // Always print the full matrix so CI cannot hide a failing row.
    const header = ['type', ...COLUMNS].join('\t');
    const rows = ASSET_TYPES.map((t) => [t, ...COLUMNS.map((c) => matrix[t][c])].join('\t'));
    // eslint-disable-next-line no-console
    console.log(['UI parity matrix (Y=present, -=missing):', header, ...rows].join('\n'));

    if (misses.length) {
      throw new Error(
        `UI parity gaps (${misses.length}):\n` +
          misses.map((m) => `  · ${m}`).join('\n') +
          `\nEvery type in ASSET_TYPES must have ListClient, Pagination, Actions, VersionTable, and ContentBlockEditor|ModelCardEditor.`,
      );
    }
  });
});
