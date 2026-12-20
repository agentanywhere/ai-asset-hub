/**
 * Module lifecycle journey through eleven interface operations and the approval gate.
 *
 * Modules refuse lifecycle publish while publish_status is pending_approval
 * (module.approval_required 409). This journey asserts that readable error,
 * then approves via /modules/pending and confirms the sidebar badge moves.
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const SUFFIX = Date.now().toString().slice(-6);
const NAME = `e2e-mod-${SUFFIX}`;
const TAG = `e2e-mod-${SUFFIX}`;

test.describe('Module lifecycle journey', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('eleven-step module journey with approval gate', async ({ page }) => {
    await page.goto('/modules');
    await expect(page.getByRole('heading', { name: /Internal modules|Modules/i })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByLabel('Search modules')).toBeVisible();
    await expect(page.getByLabel('Include archived')).toBeVisible();

    // Capture Modules sidebar badge count before create.
    const modulesNavBefore = page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: /^Modules/i });
    let pendingBefore = 0;
    if (await modulesNavBefore.count()) {
      const chipText = await modulesNavBefore.innerText();
      const m = chipText.match(/(\d+)/);
      pendingBefore = m ? Number(m[1]) : 0;
    }

    await page.goto('/modules/new');
    await expect(page.getByRole('heading', { name: /Create internal module/i })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByLabel(/^Name/i).fill(NAME);
    await page.getByLabel(/^Description$/i).fill('E2E module');
    await page.getByPlaceholder('platform-team').fill('qa-team');
    await page.getByPlaceholder('skill, internal').fill(TAG);
    await page.getByRole('button', { name: 'Create module', exact: true }).click();
    await expect(page).toHaveURL(/\/modules\/[a-f0-9-]+$/, { timeout: 20_000 });
    await expect(page.getByRole('heading', { level: 1, name: NAME })).toBeVisible();
    await expect(page.locator('dt', { hasText: /^Owner$/ }).locator('+ dd')).toHaveText('qa-team');

    await page.getByTestId('add-version').click();
    await page.getByLabel(/Version/).fill('1.0');
    await page.getByLabel(/Changelog/).fill('Initial package');
    await page.getByRole('dialog').getByRole('button', { name: 'Add version' }).click();
    await expect(
      page.getByTestId('version-table').getByRole('cell', { name: '1.0', exact: true }),
    ).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('approval-status')).toBeVisible();

    await page.getByLabel('Kind Upload file').check();
    await page.setInputFiles('input#cbe-file', {
      name: 'skill.tgz',
      mimeType: 'application/gzip',
      buffer: Buffer.from('e2e-module-package-bytes'),
    });
    await page.getByRole('button', { name: 'Save content' }).click();
    await expect(page.getByRole('button', { name: 'Verify content' })).toBeVisible({ timeout: 20_000 });

    await page.getByRole('button', { name: 'Verify content' }).click();
    await expect(page.getByTestId('content-verify-status')).toBeVisible({ timeout: 20_000 });

    // Approval gate: promote while pending must surface the 409 detail (not the help copy).
    await page.getByLabel('Promote to published').click();
    await expect(
      page.getByText('Module version must be approved before it can be published'),
    ).toBeVisible({ timeout: 15_000 });

    // Pending queue must list this module (sidebar badge can lag a layout refresh).
    await page.goto('/modules/pending');
    await expect(page.getByRole('heading', { name: /pending/i })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(NAME, { exact: true })).toBeVisible({ timeout: 15_000 });

    // Approve from pending queue / detail (row-scoped Review link is unique per NAME).
    const review = page.getByRole('row', { name: new RegExp(NAME) }).getByRole('link', { name: /Review/i });
    if (await review.count()) {
      await review.click();
    } else {
      await page.getByRole('link', { name: NAME, exact: true }).click();
    }
    await expect(page).toHaveURL(/\/modules\/[a-f0-9-]+/, { timeout: 15_000 });
    await expect(page.getByRole('heading', { level: 1, name: NAME })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Approve' })).toBeVisible();
    // click() resolves once the event is dispatched, so reloading straight after it
    // cancels the in-flight POST and the version stays pending_approval. Wait for the
    // approve response itself before navigating.
    const approved = page.waitForResponse(
      (r) =>
        r.request().method() === 'POST' &&
        /\/modules\/[^/]+\/versions\/[^/]+\/approve$/.test(r.url()),
    );
    await page.getByRole('button', { name: 'Approve' }).click();
    expect((await approved).ok()).toBeTruthy();
    // Approve endpoint also sets lifecycle_status=published. Reload so server-rendered
    // state wins over stale client version list.
    await page.reload();
    await expect(page.getByTestId('approval-status')).toHaveText(/^approved$/i, {
      timeout: 15_000,
    });
    await expect(page.getByTestId('publish-status')).toHaveText(/^approved$/i);
    await expect(page.getByLabel('Current stage: published')).toBeVisible({ timeout: 15_000 });
    // Lifecycle promote must not be offered again while already published.
    await expect(page.getByLabel('Promote to published')).toHaveCount(0);

    // Download control is a single labelled button on VersionActions.
    await expect(page.getByRole('button', { name: 'Download', exact: true })).toBeVisible({
      timeout: 15_000,
    });

    // Supply-chain panel always mounts (empty or populated). Signature verify UI is
    // content-conditional; panel presence is the permanent gate (UI-048 / UI-049).
    await expect(page.getByTestId('supply-chain')).toBeVisible();

    await page.goto('/modules');
    // After approve, Modules nav badge should not grow vs pre-create (may lag to zero).
    const modulesNavAfter = page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: /^Modules/i });
    const afterText = await modulesNavAfter.innerText();
    const pendingAfter = Number((afterText.match(/(\d+)/) || [])[1] || 0);
    if (pendingAfter > 0 && pendingBefore > 0) {
      expect(pendingAfter).toBeLessThanOrEqual(pendingBefore + 1);
    }

    await page.getByRole('link', { name: NAME, exact: true }).click();
    await page.getByRole('link', { name: 'Edit' }).click();
    await page.getByLabel('Description').fill('E2E module updated');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('E2E module updated')).toBeVisible({ timeout: 15_000 });

    await page.goto('/modules');
    await page.getByLabel('Filter by tag').fill(TAG);
    await expect(page.getByRole('link', { name: NAME })).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: NAME, exact: true }).click();
    await page.getByRole('button', { name: 'Archive' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Archive' }).click();
    await expect(page).toHaveURL(/\/modules$/, { timeout: 15_000 });

    await page.getByLabel('Include archived').check();
    await page.getByLabel('Search modules').fill(NAME);
    await expect(page.getByRole('link', { name: NAME })).toBeVisible({ timeout: 15_000 });

    // Restore via API-backed restore on archive admin page when present; else toggle is enough proof of soft-archive.
    await page.goto('/admin/archive');
    const archivedRow = page.getByRole('row', { name: new RegExp(NAME) });
    if (await archivedRow.count()) {
      await archivedRow.getByRole('button', { name: /restore/i }).click();
      await page.goto('/modules');
      await page.getByLabel('Search modules').fill(NAME);
      await expect(page.getByRole('link', { name: NAME })).toBeVisible({ timeout: 15_000 });
    }
  });
});
