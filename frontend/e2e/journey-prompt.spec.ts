/**
 * Prompt lifecycle journey through eleven interface operations.
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const SUFFIX = Date.now().toString().slice(-6);
const NAME = `e2e-prompt-${SUFFIX}`;
const TAG = `e2e-prompt-${SUFFIX}`;

test.describe('Prompt lifecycle journey', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('eleven-step prompt journey', async ({ page }) => {
    await page.goto('/prompts');
    await expect(page.getByRole('heading', { name: /Prompt/i })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByLabel('Search prompts')).toBeVisible();
    await expect(page.getByLabel('Include archived')).toBeVisible();

    await page.goto('/prompts/new');
    await page.getByLabel(/Name/).fill(NAME);
    await page.getByLabel('Description').fill('E2E prompt');
    await page.getByLabel('Owner').fill('qa-team');
    const tagField = page.getByLabel(/^Tags/i);
    if (await tagField.count()) {
      await tagField.fill(TAG);
    } else {
      await page.getByPlaceholder(/tag/i).fill(TAG);
      await page.keyboard.press('Enter').catch(() => undefined);
    }
    const versionField = page.getByLabel(/^Version$/i);
    if (await versionField.count()) {
      await versionField.fill('1.0');
    }
    const template = page.getByLabel(/^Template$/i);
    if (await template.count()) {
      await template.fill('Hello {{name}}');
    }
    await page.getByRole('button', { name: /Register|Create|Add prompt/i }).click();
    await expect(page).toHaveURL(/\/prompts\/[a-f0-9-]+$/, { timeout: 20_000 });
    await expect(page.getByRole('heading', { level: 1, name: NAME })).toBeVisible();

    await page.getByTestId('add-version').click();
    await page.getByLabel(/Version/).fill('1.1');
    await page.getByLabel(/Template/).fill('Hello {{name}} - v1.1');
    await page.getByRole('dialog').getByRole('button', { name: 'Add version' }).click();
    await expect(
      page.getByTestId('version-table').getByRole('cell', { name: '1.1', exact: true }),
    ).toBeVisible({ timeout: 10_000 });

    await page.getByLabel('Kind Inline text').check();
    await page.getByLabel('Inline content').fill('Hello {{name}} - verified inline');
    await page.getByRole('button', { name: 'Save content' }).click();
    await expect(page.getByRole('button', { name: 'Verify content' })).toBeVisible({ timeout: 15_000 });

    await page.getByRole('button', { name: 'Verify content' }).click();
    await expect(page.getByTestId('content-verify-status')).toBeVisible({ timeout: 20_000 });

    await page.getByLabel('Promote to published').click();
    await expect(page.getByLabel('Current stage: published')).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: 'Edit' }).click();
    await page.getByLabel('Description').fill('E2E prompt updated');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('E2E prompt updated')).toBeVisible({ timeout: 15_000 });

    await page.goto('/prompts');
    await page.getByLabel('Filter by tag').fill(TAG);
    await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: NAME, exact: true }).click();
    await page.getByRole('button', { name: 'Archive' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Archive' }).click();
    await expect(page).toHaveURL(/\/prompts$/, { timeout: 15_000 });
    await page.goto('/admin/archive');
    const archivedRow = page.getByRole('row', { name: new RegExp(NAME) });
    if (await archivedRow.count()) {
      await archivedRow.getByRole('button', { name: /restore/i }).click();
      await page.goto('/prompts');
      await page.getByLabel('Search prompts').fill(NAME);
      await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({ timeout: 15_000 });
    } else {
      await expect(page.getByRole('heading', { level: 1, name: /^Archive$/i })).toBeVisible();
    }
  });
});
