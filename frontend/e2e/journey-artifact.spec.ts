/**
 * Artefact lifecycle journey through eleven interface operations.
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const SUFFIX = Date.now().toString().slice(-6);
const NAME = `e2e-art-${SUFFIX}`;
const TAG = `e2e-art-${SUFFIX}`;

test.describe('Artifact lifecycle journey', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('eleven-step artifact journey', async ({ page }) => {
    await page.goto('/artifacts');
    await expect(page.getByRole('heading', { name: 'Artifacts' })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByLabel('Search artifacts')).toBeVisible();

    await page.goto('/artifacts/new');
    await expect(page.getByRole('heading', { name: 'Register artifact' })).toBeVisible({ timeout: 15_000 });
    await page.getByLabel(/^Name \*$/).fill(NAME);
    await page.getByLabel(/^Description$/).fill('E2E artifact');
    await page.getByLabel(/^Owner$/).fill('qa-team');
    await page.getByLabel(/^Tags \(comma-separated\)$/).fill(TAG);
    // Do not press Enter in the tags field: it submits the form early.
    await page.getByRole('button', { name: 'Register artifact', exact: true }).click();
    await expect(page).toHaveURL(/\/artifacts\/[a-f0-9-]+$/, { timeout: 30_000 });
    await expect(page.getByRole('heading', { level: 1, name: NAME })).toBeVisible();

    await page.getByTestId('add-version').click();
    await page.getByLabel(/Version/).fill('1.1');
    await page.getByRole('dialog').getByRole('button', { name: 'Add version' }).click();
    await expect(
      page.getByTestId('version-table').getByRole('cell', { name: '1.1', exact: true }),
    ).toBeVisible({ timeout: 10_000 });

    await page.getByLabel('Kind Upload file').check();
    await page.setInputFiles('input#cbe-file', {
      name: 'tiny.bin',
      mimeType: 'application/octet-stream',
      buffer: Buffer.from('e2e-artifact-bytes'),
    });
    await page.getByRole('button', { name: 'Save content' }).click();
    await expect(page.getByRole('button', { name: 'Download file' })).toBeVisible({ timeout: 20_000 });

    await page.getByRole('button', { name: 'Verify content' }).click();
    await expect(page.getByTestId('content-verify-status')).toBeVisible({ timeout: 20_000 });

    await page.getByLabel('Promote to published').click();
    await expect(page.getByLabel('Current stage: published')).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: 'Edit' }).click();
    await page.getByLabel('Description').fill('E2E artifact updated');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('E2E artifact updated')).toBeVisible({ timeout: 15_000 });

    await page.goto('/artifacts');
    await page.getByLabel('Search artifacts').fill(NAME);
    await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: NAME, exact: true }).click();
    await page.getByRole('button', { name: 'Archive' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Archive' }).click();
    await expect(page).toHaveURL(/\/artifacts$/, { timeout: 15_000 });
    await page.goto('/admin/archive');
    const archivedRow = page.getByRole('row', { name: new RegExp(NAME) });
    if (await archivedRow.count()) {
      await archivedRow.getByRole('button', { name: /restore/i }).click();
      await page.goto('/artifacts');
      await page.getByLabel('Search artifacts').fill(NAME);
      await expect(page.getByRole('link', { name: NAME, exact: true })).toBeVisible({ timeout: 15_000 });
    } else {
      await expect(page.getByRole('heading', { level: 1, name: /^Archive$/i })).toBeVisible();
    }
  });
});
