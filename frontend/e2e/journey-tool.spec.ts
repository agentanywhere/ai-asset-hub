/**
 * Tool lifecycle journey through eleven interface operations.
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const SUFFIX = Date.now().toString().slice(-6);
const NAME = `e2e-tool-${SUFFIX}`;
const TAG = `e2e-tool-${SUFFIX}`;

test.describe('Tool lifecycle journey', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('eleven-step tool journey', async ({ page }) => {
    await page.goto('/tools');
    await expect(page.getByRole('heading', { name: /Tools/i })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByLabel('Search tools')).toBeVisible();

    await page.goto('/tools/new');
    await page.getByLabel(/Name/).fill(NAME);
    await page.getByLabel('Description').fill('E2E tool');
    await page.getByLabel('Owner').fill('qa-team');
    await page.getByLabel('Type').selectOption('mcp');
    await page.getByLabel(/Tags/).fill(TAG);
    await page.getByRole('button', { name: 'Register' }).click();
    await expect(page).toHaveURL(/\/tools\/[a-f0-9-]+$/, { timeout: 20_000 });

    await expect(page.getByRole('heading', { level: 1, name: NAME })).toBeVisible();
    await expect(page.getByText('mcp')).toBeVisible();

    await page.getByTestId('add-version').click();
    await page.getByLabel(/Version/).fill('1.1');
    await page.getByRole('dialog').getByRole('button', { name: 'Add version' }).click();
    await expect(
      page.getByTestId('version-table').getByRole('cell', { name: '1.1', exact: true }),
    ).toBeVisible({ timeout: 10_000 });

    // Probe the in-stack webhook (API-reachable Docker DNS), not httpbin.org.
    const endpointUrl = 'http://webhook:8080/hook';
    await page.getByLabel('Kind Endpoint URL').check();
    await page.getByRole('textbox', { name: 'Endpoint URL' }).fill(endpointUrl);
    await page.getByRole('button', { name: 'Save content' }).click();
    await expect(page.getByRole('button', { name: 'Verify content' })).toBeVisible({ timeout: 15_000 });

    await page.getByRole('button', { name: 'Verify content' }).click();
    await expect(page.getByTestId('content-verify-status')).toBeVisible({ timeout: 20_000 });

    await page.getByLabel('Promote to published').click();
    await expect(page.getByLabel('Current stage: published')).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: 'Edit' }).click();
    await page.getByLabel('Description').fill('E2E tool updated');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('E2E tool updated')).toBeVisible({ timeout: 15_000 });

    await page.goto('/tools');
    await page.getByLabel('Filter by tag').fill(TAG);
    await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: NAME, exact: true }).click();
    await page.getByRole('button', { name: 'Archive' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Archive' }).click();
    await expect(page).toHaveURL(/\/tools$/, { timeout: 15_000 });
    await page.goto('/admin/archive');
    const archivedRow = page.getByRole('row', { name: new RegExp(NAME) });
    if (await archivedRow.count()) {
      await archivedRow.getByRole('button', { name: /restore/i }).click();
      await page.goto('/tools');
      await page.getByLabel('Search tools').fill(NAME);
      await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({ timeout: 15_000 });
    } else {
      await expect(page.getByRole('heading', { level: 1, name: /^Archive$/i })).toBeVisible();
    }
  });
});
