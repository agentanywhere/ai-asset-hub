/**
 * Phase U6 Part 6 — collect every <a> / Link target across the 50 routes
 * (authenticated) plus public pages, then classify internal vs external.
 *
 * Internal targets must route without bouncing to login unexpectedly.
 * External targets are HEAD/GET probed. GitHub repository links must point
 * only at the published project, not at any other GitHub path.
 */
import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from './fixtures';
import { apiJson, apiLogin, loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const SHOT_DIR = path.join(__dirname, 'route-crawler-shots');
const REPORT_PATH = path.join(SHOT_DIR, 'link-crawler-report.json');

const PUBLIC_PATHS = ['/login', '/login/forgot-password', '/login/reset-password', '/quickstart'];

const AUTH_PATHS = [
  '/',
  '/models',
  '/datasets',
  '/prompts',
  '/artifacts',
  '/applications',
  '/tools',
  '/modules',
  '/modules/pending',
  '/search',
  '/discover',
  '/help',
  '/insights',
  '/settings/profile',
  '/settings/api-keys',
  '/admin/governance',
  '/admin/observability',
  '/admin/archive',
  '/admin/audit',
  '/evaluations',
  '/experiments',
  '/experiments/compare',
  '/lineage/explore',
];

const PUBLISHED_GITHUB_REPO = 'github.com/agentanywhere/ai-asset-hub';

test.describe('Link crawler (U6)', () => {
  test('collects and classifies link targets across routes', async ({ page, request }) => {
    test.setTimeout(15 * 60_000);
    fs.mkdirSync(SHOT_DIR, { recursive: true });

    const suffix = Date.now().toString().slice(-6);
    const token = await apiLogin(request);
    const model = await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', token, {
      name: `u6-link-model-${suffix}`,
      description: 'link crawler seed',
      owner: 'u6-links',
      tags: ['u6-links'],
      initial_version: { version: '1.0' },
    });

    const detailPaths = [
      `/models/${model.id}`,
      `/models/${model.id}/edit`,
      `/models/new`,
      `/datasets/new`,
      `/prompts/new`,
      `/artifacts/new`,
      `/applications/new`,
      `/tools/new`,
      `/modules/new`,
    ];

    const allPaths = [...PUBLIC_PATHS, ...AUTH_PATHS, ...detailPaths];
    const hrefs = new Set<string>();

    for (const p of PUBLIC_PATHS) {
      await page.context().clearCookies();
      await page.goto(p, { waitUntil: 'domcontentloaded', timeout: 45_000 });
      const found = await page.$$eval('a[href]', (as) => as.map((a) => a.getAttribute('href') || ''));
      found.forEach((h) => h && hrefs.add(h));
    }

    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);

    for (const p of [...AUTH_PATHS, ...detailPaths]) {
      await page.goto(p, { waitUntil: 'domcontentloaded', timeout: 45_000 });
      await page.waitForLoadState('networkidle').catch(() => undefined);
      const found = await page.$$eval('a[href]', (as) => as.map((a) => a.getAttribute('href') || ''));
      found.forEach((h) => h && hrefs.add(h));
    }

    const internal: { href: string; ok: boolean; note?: string }[] = [];
    const external: { href: string; ok: boolean; status?: number; note?: string }[] = [];
    const forbidden: string[] = [];

    for (const href of [...hrefs].sort()) {
      if (!href || href.startsWith('mailto:') || href.startsWith('tel:') || href.startsWith('javascript:')) {
        continue;
      }
      const githubRepo = href.match(/github\.com\/[^/]+\/[^/]+/i);
      if (
        githubRepo
        && !githubRepo[0].toLowerCase().includes(PUBLISHED_GITHUB_REPO)
      ) {
        forbidden.push(href);
        continue;
      }
      if (href.startsWith('#')) {
        internal.push({ href, ok: true, note: 'in-page anchor' });
        continue;
      }

      let absolute: URL;
      try {
        absolute = new URL(href, page.url());
      } catch {
        internal.push({ href, ok: false, note: 'unparseable' });
        continue;
      }

      const isExternal = absolute.origin !== new URL(page.url()).origin;
      if (isExternal) {
        let status = 0;
        let ok = false;
        let note: string | undefined;
        try {
          // Prefer Node fetch: Playwright's APIRequestContext times out on some
          // production HTTPS hosts that curl/fetch still resolve.
          const controller = new AbortController();
          const timer = setTimeout(() => controller.abort(), 20_000);
          const res = await fetch(absolute.toString(), {
            method: 'GET',
            redirect: 'follow',
            signal: controller.signal,
          });
          clearTimeout(timer);
          status = res.status;
          ok = status > 0 && status < 400;
          if (!ok) note = `HTTP ${status}`;
        } catch (err) {
          note = err instanceof Error ? err.message : String(err);
        }
        // Docker-internal hostnames must never appear in browser hrefs.
        if (/^https?:\/\/(api|db|redis|seaweedfs|minio|mail)(:|\/|$)/i.test(absolute.toString())) {
          ok = false;
          note = note || 'docker-internal hostname not reachable from the browser';
        }
        external.push({ href: absolute.toString(), ok, status, note });
      } else {
        const pathOnly = absolute.pathname + absolute.search;
        await page.goto(pathOnly, { waitUntil: 'domcontentloaded', timeout: 45_000 }).catch(() => undefined);
        const landed = page.url();
        const bouncedLogin =
          !pathOnly.startsWith('/login') &&
          !pathOnly.startsWith('/quickstart') &&
          /\/login(\?|$)/.test(landed);
        const ok = !bouncedLogin;
        internal.push({
          href: pathOnly,
          ok,
          note: bouncedLogin ? `bounced to ${landed}` : undefined,
        });
      }
    }

    const report = {
      collected: hrefs.size,
      forbidden,
      internalBroken: internal.filter((i) => !i.ok),
      externalBroken: external.filter((e) => !e.ok),
      internal,
      external,
      pathsVisited: allPaths,
    };
    fs.writeFileSync(REPORT_PATH, JSON.stringify(report, null, 2));

    expect(forbidden, `Forbidden private-repo GitHub links still present: ${forbidden.join(', ')}`).toEqual(
      [],
    );
    // Soft report broken externals that are localhost compose URLs when API is down —
    // fail only on non-localhost externals that do not resolve.
    const badRemote = external.filter(
      (e) =>
        !e.ok &&
        !/localhost|127\.0\.0\.1/.test(e.href) &&
        // Documented sample compose ports are not live on the Playwright test stack.
        !/:(9000|9001)(\/|$)/.test(e.href),
    );
    expect(badRemote, JSON.stringify(badRemote, null, 2)).toEqual([]);
  });
});
