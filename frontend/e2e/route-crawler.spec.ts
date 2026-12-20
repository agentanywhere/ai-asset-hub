/**
 * Phase U6 route crawler — acceptance gate for CSS retirement.
 *
 * Enumerates all 50 app/page.tsx routes, authenticates, visits each, and asserts:
 * - no uncaught console errors
 * - no failed network responses other than deliberate 401 / 404
 * - a non-empty main region
 *
 * Screenshots land under e2e/route-crawler-shots/ for human review (gitignored).
 * Also asserts /quickstart is public (with and without trailing slash).
 *
 * Pre-existing failures are reported as baseline defects; they must not be
 * "fixed" silently during retirement, and they must not mask a regression.
 */
import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from './fixtures';
import {
  apiJson,
  apiLogin,
  loginAsAdmin,
  dismissOnboardingIfPresent,
  getDeploymentEdition,
} from './helpers';

const SHOT_DIR = path.join(__dirname, 'route-crawler-shots');
const REPORT_PATH = path.join(SHOT_DIR, 'crawler-report.json');

type SeedIds = {
  modelId: string;
  datasetId: string;
  promptId: string;
  artifactId: string;
  applicationId: string;
  toolId: string;
  moduleId: string;
  experimentId: string;
  evaluationId: string;
};

type RouteDef = {
  /** Stable name for screenshots / report keys */
  name: string;
  /** Path with {id} placeholders resolved via seed */
  path: (ids: SeedIds) => string;
  /** Routes that do not require auth */
  public?: boolean;
  /** Page intentionally renders a Community refusal when Commercial APIs return 403. */
  commercial?: boolean;
};

/** All 50 page.tsx routes under frontend/app. */
const ROUTES: RouteDef[] = [
  { name: 'login', path: () => '/login', public: true },
  { name: 'login-forgot-password', path: () => '/login/forgot-password', public: true },
  { name: 'login-reset-password', path: () => '/login/reset-password', public: true },
  { name: 'quickstart', path: () => '/quickstart', public: true },
  { name: 'dashboard', path: () => '/' },
  { name: 'models', path: () => '/models' },
  { name: 'models-new', path: () => '/models/new' },
  { name: 'models-detail', path: (ids) => `/models/${ids.modelId}` },
  { name: 'models-edit', path: (ids) => `/models/${ids.modelId}/edit` },
  { name: 'datasets', path: () => '/datasets' },
  { name: 'datasets-new', path: () => '/datasets/new' },
  { name: 'datasets-detail', path: (ids) => `/datasets/${ids.datasetId}` },
  { name: 'datasets-edit', path: (ids) => `/datasets/${ids.datasetId}/edit` },
  { name: 'prompts', path: () => '/prompts' },
  { name: 'prompts-new', path: () => '/prompts/new' },
  { name: 'prompts-detail', path: (ids) => `/prompts/${ids.promptId}` },
  { name: 'prompts-edit', path: (ids) => `/prompts/${ids.promptId}/edit` },
  { name: 'artifacts', path: () => '/artifacts' },
  { name: 'artifacts-new', path: () => '/artifacts/new' },
  { name: 'artifacts-detail', path: (ids) => `/artifacts/${ids.artifactId}` },
  { name: 'artifacts-edit', path: (ids) => `/artifacts/${ids.artifactId}/edit` },
  { name: 'applications', path: () => '/applications' },
  { name: 'applications-new', path: () => '/applications/new' },
  { name: 'applications-detail', path: (ids) => `/applications/${ids.applicationId}` },
  { name: 'applications-edit', path: (ids) => `/applications/${ids.applicationId}/edit` },
  { name: 'tools', path: () => '/tools' },
  { name: 'tools-new', path: () => '/tools/new' },
  { name: 'tools-detail', path: (ids) => `/tools/${ids.toolId}` },
  { name: 'tools-edit', path: (ids) => `/tools/${ids.toolId}/edit` },
  { name: 'modules', path: () => '/modules' },
  { name: 'modules-new', path: () => '/modules/new' },
  { name: 'modules-detail', path: (ids) => `/modules/${ids.moduleId}` },
  { name: 'modules-edit', path: (ids) => `/modules/${ids.moduleId}/edit` },
  { name: 'modules-pending', path: () => '/modules/pending' },
  { name: 'search', path: () => '/search' },
  { name: 'discover', path: () => '/discover' },
  { name: 'help', path: () => '/help' },
  { name: 'insights', path: () => '/insights' },
  { name: 'settings-profile', path: () => '/settings/profile' },
  { name: 'settings-api-keys', path: () => '/settings/api-keys' },
  { name: 'admin-governance', path: () => '/admin/governance' },
  { name: 'admin-observability', path: () => '/admin/observability', commercial: true },
  { name: 'admin-archive', path: () => '/admin/archive' },
  { name: 'admin-audit', path: () => '/admin/audit' },
  { name: 'evaluations', path: () => '/evaluations', commercial: true },
  {
    name: 'evaluations-detail',
    path: (ids) => `/evaluations/${ids.evaluationId}`,
    commercial: true,
  },
  { name: 'experiments', path: () => '/experiments', commercial: true },
  {
    name: 'experiments-detail',
    path: (ids) => `/experiments/${ids.experimentId}`,
    commercial: true,
  },
  { name: 'experiments-compare', path: () => '/experiments/compare', commercial: true },
  { name: 'lineage-explore', path: () => '/lineage/explore', commercial: true },
];

test.describe.configure({ mode: 'serial' });

test.describe('Route crawler (U6 safety net)', () => {
  test('enumerates exactly 50 page routes', () => {
    expect(ROUTES).toHaveLength(50);
  });

  test('visits every route (auth + public) and captures screenshots', async ({ page, request }) => {
    test.setTimeout(20 * 60_000);
    expect(ROUTES).toHaveLength(50);
    fs.mkdirSync(SHOT_DIR, { recursive: true });

    const suffix = Date.now().toString().slice(-6);
    const token = await apiLogin(request);
    const edition = await getDeploymentEdition(request);

    const model = await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', token, {
      name: `u6-crawl-model-${suffix}`,
      description: 'route crawler seed',
      owner: 'u6-crawler',
      tags: ['u6-crawler'],
      initial_version: { version: '1.0' },
    });
    const dataset = await apiJson<{ id: string }>(request, 'POST', '/api/v1/datasets', token, {
      name: `u6-crawl-dataset-${suffix}`,
      description: 'route crawler seed',
      owner: 'u6-crawler',
      tags: ['u6-crawler'],
      initial_version: { version: '1.0' },
    });
    const prompt = await apiJson<{ id: string }>(request, 'POST', '/api/v1/prompts', token, {
      name: `u6-crawl-prompt-${suffix}`,
      description: 'route crawler seed',
      owner: 'u6-crawler',
      tags: ['u6-crawler'],
      initial_version: { version: '1.0', template: 'hello {{name}}' },
    });
    const artifact = await apiJson<{ id: string }>(request, 'POST', '/api/v1/artifacts', token, {
      name: `u6-crawl-artifact-${suffix}`,
      description: 'route crawler seed',
      owner: 'u6-crawler',
      tags: ['u6-crawler'],
      type: 'weights',
    });
    const application = await apiJson<{ id: string }>(request, 'POST', '/api/v1/applications', token, {
      name: `u6-crawl-app-${suffix}`,
      description: 'route crawler seed',
      owner: 'u6-crawler',
      tags: ['u6-crawler'],
    });
    const tool = await apiJson<{ id: string }>(request, 'POST', '/api/v1/tools', token, {
      name: `u6-crawl-tool-${suffix}`,
      description: 'route crawler seed',
      owner: 'u6-crawler',
      tags: ['u6-crawler'],
    });
    const moduleAsset = await apiJson<{ id: string }>(request, 'POST', '/api/v1/modules', token, {
      name: `u6-crawl-module-${suffix}`,
      description: 'route crawler seed',
      owner: 'u6-crawler',
      tags: ['u6-crawler'],
    });
    let experimentId = '00000000-0000-4000-8000-000000000091';
    let evaluationId = '00000000-0000-4000-8000-000000000092';
    if (edition === 'enterprise') {
      const experiment = await apiJson<{ id: string }>(
        request,
        'POST',
        '/api/v1/experiments/runs',
        token,
        {
          name: `u6-crawl-exp-${suffix}`,
          status: 'pending',
          model_id: model.id,
          dataset_id: dataset.id,
        },
      );
      const evaluation = await apiJson<{ id: string }>(
        request,
        'POST',
        '/api/v1/evaluations/runs',
        token,
        {
          name: `u6-crawl-eval-${suffix}`,
          model_id: model.id,
          dataset_id: dataset.id,
          prompt_id: prompt.id,
        },
      );
      experimentId = experiment.id;
      evaluationId = evaluation.id;
    }

    const ids: SeedIds = {
      modelId: model.id,
      datasetId: dataset.id,
      promptId: prompt.id,
      artifactId: artifact.id,
      applicationId: application.id,
      toolId: tool.id,
      moduleId: moduleAsset.id,
      experimentId,
      evaluationId,
    };

    type RouteResult = {
      name: string;
      path: string;
      theme: 'light' | 'dark';
      ok: boolean;
      consoleErrors: string[];
      failedRequests: { url: string; status: number }[];
      mainEmpty: boolean;
      note?: string;
    };
    const results: RouteResult[] = [];

    async function visit(route: RouteDef, theme: 'light' | 'dark') {
      const urlPath = route.path(ids);
      const consoleErrors: string[] = [];
      const failedRequests: { url: string; status: number }[] = [];
      let note: string | undefined;

      const onConsole = (msg: import('@playwright/test').ConsoleMessage) => {
        if (msg.type() !== 'error') return;
        const text = msg.text();
        // Align with network policy: 401/404 resource loads are allowed.
        if (/status of 40[14]\b/i.test(text) || /\b40[14] \(Not Found|Unauthorized\)/i.test(text)) {
          return;
        }
        if (edition === 'community' && route.commercial && /\b403\b/.test(text)) {
          return;
        }
        consoleErrors.push(text);
      };
      const onResponse = (res: import('@playwright/test').Response) => {
        const status = res.status();
        if (edition === 'community' && route.commercial && status === 403) {
          return;
        }
        if (status >= 400 && status !== 401 && status !== 404) {
          failedRequests.push({ url: res.url(), status });
        }
      };
      page.on('console', onConsole);
      page.on('pageerror', (err) => consoleErrors.push(String(err)));
      page.on('response', onResponse);

      let mainEmpty = true;
      try {
        await page.evaluate((t) => {
          try {
            if (t === 'dark') {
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
        }, theme);

        if (route.public) {
          await page.context().clearCookies();
        }

        await page.goto(urlPath, { waitUntil: 'domcontentloaded', timeout: 45_000 });
        await page.waitForLoadState('networkidle').catch(() => undefined);
        await page.waitForTimeout(300);

        const finalUrl = page.url();
        if (route.public) {
          const isLoginFlow = urlPath === '/login' || urlPath.startsWith('/login/');
          if (!isLoginFlow && /\/login(\?|$)/.test(finalUrl)) {
            note = `public route bounced to login (${finalUrl})`;
          } else if (isLoginFlow && !/\/login/.test(finalUrl)) {
            note = `login flow left /login (${finalUrl})`;
          }
        } else if (/\/login(\?|$)/.test(finalUrl)) {
          note = `authenticated route bounced to login (${finalUrl})`;
        }

        const main = page.locator('main').first();
        const mainVisible = await main.isVisible().catch(() => false);
        if (!mainVisible) {
          note = note || 'main landmark missing or not visible';
          mainEmpty = true;
        } else {
          const mainText = ((await main.innerText().catch(() => '')) || '').trim();
          mainEmpty = mainText.length === 0;
          if (mainEmpty) note = note || 'main landmark is empty';
        }

        const shotName = `${route.name}--${theme}.png`;
        await page.screenshot({
          path: path.join(SHOT_DIR, shotName),
          fullPage: true,
        });
      } catch (err) {
        note = `visit threw: ${err instanceof Error ? err.message : String(err)}`;
        await page.screenshot({
          path: path.join(SHOT_DIR, `${route.name}--${theme}.png`),
          fullPage: true,
        }).catch(() => undefined);
      } finally {
        page.off('console', onConsole);
        page.off('response', onResponse);
      }

      const ok =
        !note && consoleErrors.length === 0 && failedRequests.length === 0 && !mainEmpty;
      results.push({
        name: route.name,
        path: urlPath,
        theme,
        ok,
        consoleErrors: consoleErrors.slice(0, 10),
        failedRequests: failedRequests.slice(0, 20),
        mainEmpty,
        note,
      });
    }

    // Public routes first (no session), then authenticated routes.
    for (const theme of ['light', 'dark'] as const) {
      for (const route of ROUTES.filter((r) => r.public)) {
        await visit(route, theme);
      }
    }

    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);

    for (const theme of ['light', 'dark'] as const) {
      for (const route of ROUTES.filter((r) => !r.public)) {
        await visit(route, theme);
      }
    }

    fs.writeFileSync(REPORT_PATH, JSON.stringify({ generatedAt: new Date().toISOString(), ids, results }, null, 2));

    const failures = results.filter((r) => !r.ok);
    const baselinePath = path.join(__dirname, 'route-crawler-baseline.json');
    if (fs.existsSync(baselinePath)) {
      const baseline = JSON.parse(fs.readFileSync(baselinePath, 'utf8')) as {
        failures: { name: string; theme: string; path: string }[];
      };
      const baselineKeys = new Set(baseline.failures.map((f) => `${f.name}::${f.theme}`));
      const newFailures = failures.filter((f) => !baselineKeys.has(`${f.name}::${f.theme}`));
      const resolved = baseline.failures.filter(
        (f) => !failures.some((r) => r.name === f.name && r.theme === f.theme),
      );
      expect(
        newFailures,
        `New route-crawler regressions (not in baseline): ${JSON.stringify(newFailures, null, 2)}`,
      ).toEqual([]);
      if (resolved.length) {
        await test.info().attach('resolved-baseline-failures', {
          body: Buffer.from(JSON.stringify(resolved, null, 2)),
          contentType: 'application/json',
        });
      }
    } else {
      const baselinePayload = {
        generatedAt: new Date().toISOString(),
        failures: failures.map((f) => ({
          name: f.name,
          theme: f.theme,
          path: f.path,
          consoleErrors: f.consoleErrors,
          failedRequests: f.failedRequests,
          mainEmpty: f.mainEmpty,
          note: f.note,
        })),
      };
      fs.writeFileSync(
        path.join(SHOT_DIR, 'proposed-baseline.json'),
        JSON.stringify(baselinePayload, null, 2),
      );
      expect(
        failures,
        `Route crawler baseline defects (commit e2e/route-crawler-baseline.json if pre-existing):\n${JSON.stringify(failures, null, 2)}`,
      ).toEqual([]);
    }
  });

  test('quickstart is reachable without a session (exact and trailing slash)', async ({ page }) => {
    await page.context().clearCookies();

    const exact = await page.goto('/quickstart', { waitUntil: 'domcontentloaded' });
    expect(exact?.status(), '/quickstart HTTP status').toBe(200);
    expect(page.url()).toMatch(/\/quickstart\/?$/);
    await expect(page.getByTestId('quickstart-root')).toBeVisible();
    expect(page.url()).not.toMatch(/\/login/);

    await page.context().clearCookies();
    const slash = await page.goto('/quickstart/', { waitUntil: 'domcontentloaded' });
    const slashUrl = page.url();
    const slashStatus = slash?.status() ?? 0;
    const bouncedToLogin = /\/login(\?|$)/.test(slashUrl);
    const onQuickstart = /\/quickstart\/?$/.test(new URL(slashUrl).pathname);
    const rootVisible = await page.getByTestId('quickstart-root').isVisible().catch(() => false);

    // Record behaviour: Next may normalise trailing slash before middleware.
    fs.mkdirSync(SHOT_DIR, { recursive: true });
    fs.writeFileSync(
      path.join(SHOT_DIR, 'quickstart-trailing-slash.json'),
      JSON.stringify(
        {
          requested: '/quickstart/',
          finalUrl: slashUrl,
          status: slashStatus,
          bouncedToLogin,
          onQuickstart,
          rootVisible,
        },
        null,
        2,
      ),
    );

    // Product requirement: trailing slash must not require auth.
    expect(bouncedToLogin, `/quickstart/ bounced to login (url=${slashUrl})`).toBe(false);
    expect(onQuickstart || rootVisible, `/quickstart/ did not resolve to quickstart (url=${slashUrl})`).toBe(
      true,
    );
  });
});
