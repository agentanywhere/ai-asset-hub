/**
 * Visual gate for UI screenshots.
 *
 * Light and dark captures are both first-class. Default theme stays light.
 *
 * Pages: login, dashboard, models list, artifacts/modules lists, model detail,
 * admin profile, search, governance, plus mobile login/dashboard.
 *
 * Masking policy:
 * - Hide or stabilize values that vary run-to-run (counts, dates, IDs, names).
 * - Keep under-test chrome visible (badges, buttons, inputs, table structure,
 *   KPI cards) with fixed placeholder content where live text would churn.
 *
 * Capture / refresh baselines (deliberate appearance change or first run):
 *   AHUB_UPDATE_VISUAL_BASELINES=1 PLAYWRIGHT_CHANNEL=chrome \
 *     npx playwright test e2e/visual-regression.spec.ts
 *
 * Compare against committed baselines (default):
 *   PLAYWRIGHT_CHANNEL=chrome npx playwright test e2e/visual-regression.spec.ts
 *
 * Baselines must be captured with PLAYWRIGHT_CHANNEL=chrome (system Chrome).
 * Bundled Chromium headless-shell is not bit-identical to those baselines.
 *
 * CI decision: this gate is **local-only**. Generic CI uses bundled
 * Chromium unless it explicitly pins system Chrome. Enabling the gate without
 * that pin would false-fail. The suite skips when CI=true and
 * PLAYWRIGHT_CHANNEL is not chrome. See docs/testing-playwright.md.
 *
 * Baselines live in e2e/visual-baselines/. Do not refresh them to green a failing
 * plumbing phase — only when the phase intends a visual change, or when the
 * gate's hide/stub methodology itself changes.
 * Documented in docs/testing-playwright.md.
 */
import { test, expect } from './fixtures';
import { loginAsAdmin } from './helpers';
import fs from 'node:fs';
import path from 'node:path';
import { PNG } from 'pngjs';
import pixelmatch from 'pixelmatch';

const BASE_DIR = path.join(__dirname, 'visual-baselines');
const UPDATE = process.env.AHUB_UPDATE_VISUAL_BASELINES === '1';
const DESKTOP_VIEWPORT = { width: 1280, height: 720 };
const MOBILE_VIEWPORT = { width: 390, height: 844 };

const STABLE_EDITION = {
  edition: 'enterprise',
  version: 'dev',
  tenant_isolation_mode: 'organization',
  smtp_configured: true,
  frontend_base_url: 'http://localhost:19000',
  login_branding: {
    product_name: null,
    tagline: null,
    sso_button_label: 'Sign in with SSO',
  },
  demo_credentials: { email: 'demo@localhost', password: 'TestStackDemo9!' },
  license_enforcement: false,
  license_valid: true,
};

/**
 * Per-page mask summary (see docs/testing-playwright.md for the table):
 *
 * login: version stamp; hero blobs (animated); form field values (caret/seed).
 *   Visible: hero chrome, badges (none), buttons, inputs (chrome), card.
 *
 * dashboard: version; nav count chips; hero metric digits; KPI digits;
 *   recent-list names/dates; analytics panel live series.
 *   Visible: KPI card chrome + accents; panel headers; badges (stabilised);
 *   sidebar icons + labels; buttons.
 *
 * models-list: version; nav counts; search field values; pagination;
 *   row identity text (stubbed to fixed fixtures); badge labels stabilised.
 *   Visible: table chrome, badges, inputs, buttons, filters.
 *
 * model-detail: version; nav counts; RSC body titles/cards/lineage/values;
 *   badges stabilised where present.
 *   Visible: shell, badge chrome, buttons.
 *
 * admin-profile: version; nav counts; form values; page titles/cards.
 *   Visible: inputs (chrome), buttons, badges if any.
 */
const GATE_CSS = `
  *, *::before, *::after { animation: none !important; transition: none !important; }
  /* Chrome varies a handful of anti-aliased Lucide stroke-edge pixels between
     fresh browser processes (seen as 5–14px on governance alone). Keep nav labels;
     hide the icons so the gate is not hostage to stroke rasterisation. */
  .sidebar svg { visibility: hidden !important; }

  /* --- Run-varying identifiers / chrome that is not under test --- */
  .app-version, .app-version-login, [data-testid="app-version"] { visibility: hidden !important; }
  .login-hero-blob { visibility: hidden !important; }
  /* U8: the masked-grid backdrop composites on its own layer; Chrome then
     flips text AA mode over it between runs (seen as 2px serif jitter on
     login-mobile-dark). Hide the decoration; headline/chips stay compared. */
  .login-hero-bg { display: none !important; }
  .onboarding-backdrop, [role="dialog"] { display: none !important; }
  .nav-count-chip, .pending-count-chip { visibility: hidden !important; }

  /* --- Stabilize under-test components: badges stay visible, label fixed --- */
  .badge,
  [data-slot="badge"] {
    font-size: 0 !important;
    letter-spacing: 0 !important;
    min-width: 4.5rem;
    min-height: 1.25rem;
    justify-content: center;
    position: relative;
  }
  .badge::after,
  [data-slot="badge"]::after {
    content: 'STATUS';
    font-size: 0.6875rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: inherit;
  }

  /* --- Counts: keep KPI / hero metric chrome; freeze digits --- */
  .dashboard-hero-metric-value,
  .dashboard-kpi-value {
    font-size: 0 !important;
    position: relative;
    display: inline-block;
    min-width: 2.5rem;
  }
  .dashboard-hero-metric-value::after,
  .dashboard-kpi-value::after {
    content: '00';
    font-size: 1.625rem;
    font-weight: 800;
    letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums;
    color: var(--text-primary);
  }
  .dashboard-hero-metric-value::after { font-size: clamp(2.5rem, 5vw, 3.25rem); }

  /* Recent lists: keep row chrome; hide live names/dates */
  .recent-list .recent-list-link,
  .recent-list .recent-list-meta { visibility: hidden !important; }
  .dashboard-panel--analytics { display: none !important; }

  /* Catalogue rows: stubbed where possible; still freeze cell text width */
  main table tbody td {
    font-size: 0 !important;
    position: relative;
  }
  main table tbody td::after {
    content: 'cell';
    font-size: 0.875rem;
    color: var(--text-primary);
    font-weight: 500;
  }
  main table tbody td .badge,
  main table tbody td [data-slot="badge"] { font-size: 0 !important; }
  /* Search SSR rows/tags vary with seed; keep two rows and one badge chrome each. */
  main .table-wrap tbody tr:nth-child(n + 3) { display: none !important; }
  main .table-wrap tbody td .badge:nth-child(n + 2),
  main .table-wrap tbody td [data-slot="badge"]:nth-child(n + 2) { display: none !important; }
  main nav[aria-label="Pagination"] { display: none !important; }

  /* Form / RSC copy that churns with seed — hide values, keep control chrome */
  main .page-title,
  main .page-subtitle,
  main .breadcrumbs,
  main .content-card,
  main .card,
  main .section-label,
  main .mono,
  main .empty-state,
  main [class*="Sovereignty"], main [class*="sovereign"],
  main .lineage-panel, main .recommendations,
  .login-form input { visibility: hidden !important; }
  main input, main textarea, main select {
    color: transparent !important;
    caret-color: transparent !important;
  }
  main input::placeholder, main textarea::placeholder { color: transparent !important; }
`;

const STABLE_MODELS_PAGE = {
  items: [
    {
      id: '00000000-0000-4000-8000-000000000001',
      name: 'Stable Model Alpha',
      description: 'Visual-gate fixture',
      version: '1.0.0',
      framework: 'pytorch',
      tags: ['gate'],
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
      lifecycle_status: 'published',
      approval_status: 'approved',
      archived: false,
    },
    {
      id: '00000000-0000-4000-8000-000000000002',
      name: 'Stable Model Beta',
      description: 'Visual-gate fixture',
      version: '1.0.0',
      framework: 'pytorch',
      tags: ['gate'],
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
      lifecycle_status: 'draft',
      approval_status: 'pending',
      archived: false,
    },
  ],
  total: 2,
  skip: 0,
  limit: 20,
};

const STABLE_ARTIFACTS_PAGE = {
  items: [
    {
      id: '00000000-0000-4000-8000-000000000011',
      name: 'Stable Artifact Alpha',
      description: 'Visual-gate fixture',
      tags: ['gate'],
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
      lifecycle_status: 'published',
      approval_status: 'approved',
      archived: false,
    },
  ],
  total: 1,
  skip: 0,
  limit: 20,
};

const STABLE_MODULES_PAGE = {
  items: [
    {
      id: '00000000-0000-4000-8000-000000000021',
      name: 'Stable Module Alpha',
      description: 'Visual-gate fixture',
      tags: ['gate'],
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
      lifecycle_status: 'published',
      approval_status: 'approved',
      archived: false,
    },
  ],
  total: 1,
  skip: 0,
  limit: 20,
};

async function stabilize(page: import('@playwright/test').Page) {
  await page.route('**/api/v1/edition', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(STABLE_EDITION),
    });
  });
  await page.route('**/api/v1/auth/oidc/config', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        enabled: false,
        organization_login_supported: false,
        sso_button_label: 'Sign in with SSO',
      }),
    });
  });
  await page.route('**/api/v1/auth/saml/config', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        enabled: false,
        organization_login_supported: false,
      }),
    });
  });
  // Client-side catalogue fetch — fixed seed so row count / badges stay stable.
  await page.route('**/api/v1/models?**', async (route) => {
    if (route.request().method() !== 'GET') {
      await route.continue();
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(STABLE_MODELS_PAGE),
    });
  });
  await page.route('**/api/v1/artifacts?**', async (route) => {
    if (route.request().method() !== 'GET') {
      await route.continue();
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(STABLE_ARTIFACTS_PAGE),
    });
  });
  await page.route('**/api/v1/modules?**', async (route) => {
    if (route.request().method() !== 'GET') {
      await route.continue();
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(STABLE_MODULES_PAGE),
    });
  });
  await page.addStyleTag({ content: GATE_CSS });
}

async function settle(page: import('@playwright/test').Page) {
  await page.evaluate(() => document.fonts.ready).catch(() => undefined);
  await page.waitForLoadState('networkidle').catch(() => undefined);
  await page.waitForTimeout(500);
}

async function reapplyGateCss(page: import('@playwright/test').Page) {
  // Style tags are document-bound; re-inject after every navigation.
  await page.addStyleTag({ content: GATE_CSS });
}

async function assertPageHealthy(page: import('@playwright/test').Page, name: string) {
  const state = await page.locator('body').evaluate((body) => ({
    childCount: body.childElementCount,
    text: body.textContent?.trim() ?? '',
  }));
  expect(state.childCount, `${name}: document body must contain rendered elements`).toBeGreaterThan(0);
  expect(state.text, `${name}: document body must not be empty`).not.toBe('');
  expect(state.text, `${name}: page rendered the Next.js application error boundary`).not.toContain(
    'Application error: a client-side exception has occurred',
  );
  await expect(
    page.locator('nextjs-portal, [data-nextjs-dialog-overlay]'),
    `${name}: Next.js error overlay must not be present`,
  ).toHaveCount(0);
}

async function capture(page: import('@playwright/test').Page, name: string) {
  const file = path.join(BASE_DIR, `${name}.png`);
  // Validate before both update and compare. A baseline refresh must never be
  // able to make an application error, overlay, or empty page canonical.
  await assertPageHealthy(page, name);
  // Prefer CSS visibility:hidden (preserves layout) over Playwright masks, which
  // paint magenta rectangles whose size tracks dynamic content width.
  const png = await page.screenshot({
    fullPage: false,
    animations: 'disabled',
    caret: 'hide',
  });
  if (UPDATE || !fs.existsSync(file)) {
    fs.mkdirSync(BASE_DIR, { recursive: true });
    fs.writeFileSync(file, png);
    return { name, pct: 0, updated: true, pixels: 0, total: 0 };
  }
  const baseline = PNG.sync.read(fs.readFileSync(file));
  const current = PNG.sync.read(png);
  if (baseline.width !== current.width || baseline.height !== current.height) {
    throw new Error(
      `${name}: size mismatch baseline ${baseline.width}x${baseline.height} vs current ${current.width}x${current.height}`,
    );
  }
  const diff = new PNG({ width: baseline.width, height: baseline.height });
  const pixels = pixelmatch(baseline.data, current.data, diff.data, baseline.width, baseline.height, {
    threshold: 0,
  });
  const total = baseline.width * baseline.height;
  const pct = total === 0 ? 0 : (pixels / total) * 100;
  if (pixels > 0) {
    fs.mkdirSync(path.join(BASE_DIR, 'diff'), { recursive: true });
    fs.writeFileSync(path.join(BASE_DIR, 'diff', `${name}.png`), PNG.sync.write(diff));
    fs.writeFileSync(path.join(BASE_DIR, 'diff', `${name}-after.png`), png);
  }
  return { name, pct, updated: false, pixels, total };
}

type Shot = {
  name: string;
  viewport: { width: number; height: number };
  theme?: 'light' | 'dark';
  run: (page: import('@playwright/test').Page) => Promise<void>;
};

async function forceTheme(page: import('@playwright/test').Page, mode: 'light' | 'dark') {
  await page.evaluate((m) => {
    try {
      if (m === 'dark') {
        // Dark is the default (U8c); clearing the key selects it.
        localStorage.removeItem('aihub-theme');
        document.documentElement.classList.add('dark');
      } else {
        localStorage.setItem('aihub-theme', 'light');
        document.documentElement.classList.remove('dark');
      }
    } catch {
      /* ignore */
    }
  }, mode);
  await page
    .waitForFunction(
      (m) => document.documentElement.classList.contains('dark') === (m === 'dark'),
      mode,
      { timeout: 5_000 },
    )
    .catch(() => undefined);
}

const lightShots: Shot[] = [
  {
    name: 'login',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await page.goto('/login');
      await settle(page);
    },
  },
  {
    name: 'dashboard',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/');
      await settle(page);
    },
  },
  {
    name: 'models-list',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/models');
      await settle(page);
    },
  },
  {
    // Artifacts differ from models: upload/download-oriented catalogue chrome.
    name: 'artifacts-list',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/artifacts');
      await settle(page);
    },
  },
  {
    // Modules differ from models: governed approval/status catalogue chrome.
    name: 'modules-list',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/modules');
      await settle(page);
    },
  },
  {
    name: 'model-detail',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/models');
      await settle(page);
      await page.getByRole('link', { name: 'Stable Model Alpha', exact: true }).click();
      // The stubbed fixture id has no server-side row, so the deterministic
      // end-state is the not-found shell. Without this wait the capture races
      // the client navigation and sometimes shoots the list instead.
      await page.waitForURL(/\/models\/00000000-/, { timeout: 15_000 });
      await expect(page.getByRole('link', { name: /back to models/i })).toBeVisible({
        timeout: 15_000,
      });
      await settle(page);
    },
  },
  {
    name: 'admin-profile',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/settings/profile');
      await settle(page);
    },
  },
  {
    // Search facets + results chrome (not covered by registry list captures).
    name: 'search',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/search?q=finance');
      await expect(page.getByTestId('search-facets')).toBeVisible({ timeout: 15_000 });
      await expect(page.getByRole('heading', { level: 1, name: /search/i })).toBeVisible();
      // SavedSearches changes from a loading paragraph to a section. Mutating
      // React-owned result nodes before that commit completes makes React call
      // insertBefore against a node the test removed, rendering the production
      // error boundary. Wait for the final client state before stabilising rows.
      await expect(page.getByTestId('saved-searches')).toBeVisible({ timeout: 15_000 });
      // SSR search cannot be browser-stubbed; replace the results region with a fixed
      // two-row fixture so seed/tag counts cannot move pixels under GATE_CSS.
      await page.evaluate(() => {
        const host = document.querySelector('main');
        if (!host) return;
        host.querySelectorAll('.section-label, .table-wrap').forEach((el) => el.remove());
        host.querySelectorAll('.content-card:not([data-testid="search-facets"])').forEach((el) => el.remove());
        const table = document.createElement('div');
        table.className = 'table-wrap';
        table.innerHTML = `<table><thead><tr><th>Type</th><th>Name</th><th>Description</th><th>Owner</th><th>Tags</th></tr></thead><tbody>
          <tr><td><span class="badge badge-accent">Model</span></td><td>Alpha</td><td>d</td><td>o</td><td><span class="badge">t</span></td></tr>
          <tr><td><span class="badge badge-accent">Model</span></td><td>Beta</td><td>d</td><td>o</td><td><span class="badge">t</span></td></tr>
        </tbody></table>`;
        host.appendChild(table);
      });
      await settle(page);
    },
  },
  {
    // Governance stacks many enterprise sections; shape differs from profile forms.
    name: 'admin-governance',
    viewport: DESKTOP_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/admin/governance');
      await expect(page.getByTestId('governance-root')).toBeVisible({ timeout: 15_000 });
      await expect(page.getByRole('heading', { level: 1, name: 'Governance' })).toBeVisible();
      await expect(page.getByRole('heading', { level: 2, name: 'Deployment' })).toBeVisible();
      await settle(page);
    },
  },
  {
    name: 'login-mobile',
    viewport: MOBILE_VIEWPORT,
    run: async (page) => {
      await page.goto('/login');
      await settle(page);
    },
  },
  {
    name: 'dashboard-mobile',
    viewport: MOBILE_VIEWPORT,
    run: async (page) => {
      await loginAsAdmin(page);
      await page.goto('/');
      await settle(page);
    },
  },
];

const shots: Shot[] = [
  ...lightShots.map((s) => ({ ...s, theme: 'light' as const })),
  ...lightShots.map((s) => ({
    ...s,
    name: `${s.name}-dark`,
    theme: 'dark' as const,
  })),
];

test.describe('Visual regression (no-op gate)', () => {
  test.use({ viewport: DESKTOP_VIEWPORT });

  test.beforeAll(() => {
    // Local-only until CI pins PLAYWRIGHT_CHANNEL=chrome (see docs/testing-playwright.md).
    if (process.env.CI && process.env.PLAYWRIGHT_CHANNEL !== 'chrome') {
      test.skip(
        true,
        'Visual gate is local-only: CI uses bundled Chromium (~31% false diff vs chrome baselines). Set PLAYWRIGHT_CHANNEL=chrome to run.',
      );
    }
  });

  test('representative pages match baselines (0% pixel diff)', async ({ page }) => {
    test.setTimeout(360_000);
    await stabilize(page);
    const results: Awaited<ReturnType<typeof capture>>[] = [];
    for (const shot of shots) {
      await page.setViewportSize(shot.viewport);
      await forceTheme(page, shot.theme ?? 'light');
      await shot.run(page);
      await forceTheme(page, shot.theme ?? 'light');
      await reapplyGateCss(page);
      results.push(await capture(page, shot.name));
    }
    const summary = results
      .map((r) => `${r.name}=${r.pct.toFixed(4)}% (${r.pixels}px)`)
      .join('; ');
    console.log(`VISUAL_DIFF ${summary}`);
    if (UPDATE) {
      console.log('VISUAL_BASELINES updated:', results.map((r) => r.name).join(', '));
      return;
    }
    for (const r of results) {
      expect(r.pixels, `${r.name} pixel diff must be 0 (got ${r.pct.toFixed(4)}%)`).toBe(0);
    }
    // This spec installs several broad API routes and changes viewport repeatedly.
    // Dispose route handlers before the shared Playwright worker exits; relying only
    // on fixture teardown can leave workers waiting after a mixed full-suite run.
    await page.unrouteAll({ behavior: 'wait' });
  });
});
