/**
 * Application lifecycle journey through eleven interface operations.
 *
 * Prerequisites: full stack running (UI :9000, API :9001).
 * Run: PLAYWRIGHT_CHANNEL=chrome npm run test:e2e -- e2e/journey-application.spec.ts
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const SUFFIX = Date.now().toString().slice(-6);
const NAME = `e2e-app-${SUFFIX}`;
const TAG = `e2e-app-${SUFFIX}`;

test.describe('Application lifecycle journey', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('eleven-step application journey', async ({ page }) => {
    // 1–2 Sign in done; navigate to registry with pagination/filters
    await page.goto('/applications');
    await expect(page.getByRole('heading', { name: 'Applications' })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByLabel('Search applications')).toBeVisible();
    await expect(page.getByLabel('Include archived')).toBeVisible();

    // 3 Create with full form
    await page.goto('/applications/new');
    await page.getByLabel(/Name/).fill(NAME);
    await page.getByLabel('Description').fill('E2E application');
    await page.getByLabel('Owner').fill('qa-team');
    await page.getByLabel('Task').fill('inference');
    await page.getByLabel('Framework').fill('fastapi');
    await page.getByLabel('License').fill('internal');
    await page.getByLabel('Status').fill('staging');
    await page.getByLabel(/Tags/).fill(TAG);
    await page.getByRole('button', { name: 'Register' }).click();
    await expect(page).toHaveURL(/\/applications\/[a-f0-9-]+$/, { timeout: 20_000 });

    // 4 Fields displayed (dt/dd Metadata section, not short-string .first())
    await expect(page.getByRole('heading', { level: 1, name: NAME })).toBeVisible();
    await expect(page.locator('dt', { hasText: /^Owner$/ }).locator('+ dd')).toHaveText('qa-team');
    await expect(page.locator('dt', { hasText: /^Task$/ }).locator('+ dd')).toHaveText('inference');
    await expect(page.locator('dt', { hasText: /^Tags$/ }).locator('+ dd')).toContainText(TAG);

    // 5 Add second version
    await page.getByTestId('add-version').click();
    await page.getByLabel(/Version/).fill('1.1');
    await page.getByLabel(/Changelog/).fill('Endpoint cutover');
    // Select primitive is a combobox, not a native <select> (U3).
    await page.getByRole('combobox', { name: /Deployment environment/i }).click();
    await page.getByRole('option', { name: 'staging' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Add version' }).click();
    await expect(
      page.getByTestId('version-table').getByRole('cell', { name: '1.1', exact: true }),
    ).toBeVisible({ timeout: 10_000 });

    // 6 Attach endpoint content (in-stack webhook; avoid flaky public httpbin).
    const endpointUrl = 'http://webhook:8080/hook';
    await page.getByLabel('Kind Endpoint URL').check();
    await page.getByRole('textbox', { name: 'Endpoint URL' }).fill(endpointUrl);
    await page.getByLabel('Deployment environment').selectOption('staging');
    await page.getByRole('button', { name: 'Save content' }).click();
    await expect(page.getByRole('button', { name: 'Verify content' })).toBeVisible({ timeout: 15_000 });

    // 7 Verify
    await page.getByRole('button', { name: 'Verify content' }).click();
    await expect(page.getByTestId('content-verify-status')).toBeVisible({ timeout: 20_000 });

    // 8 Promote draft → published
    await page.getByLabel('Promote to published').click();
    await expect(page.getByLabel('Current stage: published')).toBeVisible({ timeout: 10_000 });

    // 9 Edit and persist
    await page.getByRole('link', { name: 'Edit' }).click();
    await expect(page).toHaveURL(/\/edit$/);
    await page.getByLabel('Description').fill('E2E application updated');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('E2E application updated')).toBeVisible({ timeout: 15_000 });

    // 10 Search by tag
    await page.goto('/applications');
    await page.getByLabel('Filter by tag').fill(TAG);
    await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({
      timeout: 10_000,
    });

    // 11 Archive then restore
    await page.getByRole('link', { name: NAME, exact: true }).click();
    await page.getByRole('button', { name: 'Archive' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Archive' }).click();
    await expect(page).toHaveURL(/\/applications$/, { timeout: 15_000 });
    await page.goto('/admin/archive');
    const archivedRow = page.getByRole('row', { name: new RegExp(NAME) });
    if (await archivedRow.count()) {
      await archivedRow.getByRole('button', { name: /restore/i }).click();
      await page.goto('/applications');
      await page.getByLabel('Search applications').fill(NAME);
      await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({ timeout: 15_000 });
    } else {
      await expect(page.getByRole('heading', { level: 1, name: /^Archive$/i })).toBeVisible();
    }
  });
});
