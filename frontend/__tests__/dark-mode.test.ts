/**
 * Phase U7 dark-mode acceptance tests.
 *
 * Replaces `dark-mode-deferral.test.ts`. That guard failed if activation appeared
 * while hardcodes remained. This suite asserts the real product behaviour: the
 * toggle switches theme, the choice persists, and no component paints a literal
 * surface colour under dark. These tests must fail on pre-U7 develop and pass
 * once the theme path and token adoption land.
 */
import fs from 'node:fs';
import path from 'node:path';
import {
  THEME_BOOTSTRAP_SCRIPT,
  THEME_DARK_CLASS,
  THEME_STORAGE_KEY,
  applyTheme,
  persistTheme,
  readStoredTheme,
  setTheme,
} from '@/lib/theme';

const FRONTEND_ROOT = path.join(__dirname, '..');

function walkFiles(dir: string, out: string[] = []): string[] {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name === '.next' || entry.name === '__tests__') continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walkFiles(full, out);
    else if (/\.(tsx?|jsx?|css)$/.test(entry.name)) out.push(full);
  }
  return out;
}

/** Literal hex/rgb used as background, border, or text colour (not pure var(--token)). */
function findHardcodedSurfaceSites(): { file: string; line: number; snippet: string }[] {
  const HEX = /#[0-9a-fA-F]{3,8}\b/;
  const RGB = /\b(?:rgba?|hsla?)\([^)]+\)/;
  const PROP =
    /(?:background(?:-color|-image)?|border(?:-color)?|color|fill|stroke|box-shadow)\s*:\s*([^;{}]+)/gi;
  const INLINE =
    /(?:backgroundColor|borderColor|color|fill|stroke|background|border)\s*[:=]\s*['"`]([^'"`]+)['"`]/g;

  function isLiteral(val: string): boolean {
    const v = val.trim();
    if (/^var\(--[\w-]+\)$/.test(v)) return false;
    if (['inherit', 'currentColor', 'transparent', 'none'].includes(v)) return false;
    return HEX.test(v) || RGB.test(v) || /^(white|black)$/i.test(v);
  }

  const hits: { file: string; line: number; snippet: string }[] = [];
  const seen = new Set<string>();
  for (const root of ['app', 'components']) {
    for (const file of walkFiles(path.join(FRONTEND_ROOT, root))) {
      const rel = path.relative(FRONTEND_ROOT, file);
      // Token definition blocks may use hex; those must gain .dark overrides instead.
      // Component / rule sites that paint with literals are the defect under test.
      if (rel === path.join('app', 'globals.css')) continue;
      if (rel.startsWith(path.join('components', 'ui') + path.sep)) continue;
      const text = fs.readFileSync(file, 'utf8');
      for (const re of [PROP, INLINE]) {
        re.lastIndex = 0;
        let m: RegExpExecArray | null;
        while ((m = re.exec(text))) {
          if (!isLiteral(m[1])) continue;
          const line = text.slice(0, m.index).split('\n').length;
          const key = `${rel}:${line}`;
          if (seen.has(key)) continue;
          seen.add(key);
          hits.push({ file: rel, line, snippet: m[1].trim().slice(0, 80) });
        }
      }
    }
  }
  return hits;
}

function darkOverridesDashboardHero(): boolean {
  const css = fs.readFileSync(path.join(FRONTEND_ROOT, 'app/globals.css'), 'utf8');
  return /\.dark\s*\{[\s\S]*?--dashboard-hero-surface-start:/.test(css);
}

describe('dark mode (Phase U7)', () => {
  beforeEach(() => {
    document.documentElement.className = '';
    window.localStorage.clear();
  });

  it('ships a blocking bootstrap script that applies stored dark before paint', () => {
    const layout = fs.readFileSync(path.join(FRONTEND_ROOT, 'app/layout.tsx'), 'utf8');
    expect(layout).toMatch(/THEME_BOOTSTRAP_SCRIPT/);
    expect(layout).toMatch(/dangerouslySetInnerHTML/);
    expect(layout).toMatch(/suppressHydrationWarning/);
    expect(THEME_BOOTSTRAP_SCRIPT).toContain(THEME_STORAGE_KEY);
    expect(THEME_BOOTSTRAP_SCRIPT).toContain(THEME_DARK_CLASS);
    expect(THEME_BOOTSTRAP_SCRIPT).toMatch(/localStorage\.getItem/);
    expect(THEME_BOOTSTRAP_SCRIPT).toMatch(/classList\.add/);
  });

  it('toggle helpers switch the dark class and persist the choice', () => {
    // U8c: Hub dark is the default. No stored preference means dark.
    expect(readStoredTheme()).toBe('dark');
    setTheme('light');
    expect(document.documentElement.classList.contains(THEME_DARK_CLASS)).toBe(false);
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');
    expect(readStoredTheme()).toBe('light');

    setTheme('dark');
    expect(document.documentElement.classList.contains(THEME_DARK_CLASS)).toBe(true);
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull();
  });

  it('app bar exposes a theme control', () => {
    const appBar = fs.readFileSync(path.join(FRONTEND_ROOT, 'components/AppBar.tsx'), 'utf8');
    expect(appBar).toMatch(/ThemeToggle|theme-toggle|data-testid=["']theme-toggle["']/);
  });

  it('adds .dark overrides for dashboard hero surface tokens', () => {
    expect(darkOverridesDashboardHero()).toBe(true);
  });

  it('does not leave component-level hardcoded surface colours', () => {
    const hits = findHardcodedSurfaceSites();
    if (hits.length > 0) {
      const detail = hits
        .slice(0, 12)
        .map((h) => `${h.file}:${h.line} (${h.snippet})`)
        .join('; ');
      throw new Error(
        `Phase U7: ${hits.length} component/CSS sites still set background, border, or text ` +
          `colour to a literal instead of a semantic token. Examples: ${detail}`,
      );
    }
  });

  it('applyTheme is idempotent for the dark default', () => {
    applyTheme('dark');
    expect(document.documentElement.classList.contains(THEME_DARK_CLASS)).toBe(true);
    persistTheme('dark');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull();
  });
});
