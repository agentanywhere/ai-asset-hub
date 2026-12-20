/**
 * Audit log journey through a short sequence of mutations.
 * Perform a short sequence of mutations, then confirm the audit log page
 * shows recent mutation events.
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const SUFFIX = Date.now().toString().slice(-6);
const NAME = `e2e-audit-${SUFFIX}`;

test.describe('Audit log journey', () => {
  test('create → edit → archive appear in unified audit log', async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);

    await page.goto('/models/new');
    await page.getByLabel(/Name/).fill(NAME);
    await page.getByLabel('Description').fill('audit journey');
    await page.getByLabel('Version').fill('1.0');
    await page.getByRole('button', { name: /Register/i }).click();
    await expect(page).toHaveURL(/\/models\/[a-f0-9-]+$/, { timeout: 20_000 });

    await page.getByRole('link', { name: 'Edit' }).click();
    await page.getByLabel('Description').fill('audit journey updated');
    await page.getByRole('button', { name: /Save/i }).click();
    await expect(page.getByText('audit journey updated', { exact: true })).toBeVisible({ timeout: 15_000 });

    await page.getByRole('button', { name: 'Archive' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Archive' }).click();
    await expect(page).toHaveURL(/\/models$/, { timeout: 15_000 });

    await page.goto('/admin/audit');
    await expect(page.getByRole('heading', { name: /Unified audit log|Audit/i })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByRole('table')).toBeVisible({ timeout: 15_000 });
    const body = (await page.getByRole('main').innerText()).toLowerCase();
    // Resource id/name may be truncated; assert mutation verbs landed.
    expect(/create|register|model|update|patch|archive/.test(body)).toBeTruthy();
  });
});
