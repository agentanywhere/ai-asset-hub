/**
 * Model lifecycle journey through eleven interface operations.
 * Covers UI-004, UI-024, UI-025, UI-038, UI-039, UI-046, UI-047, UI-060.
 */
import { test, expect } from './fixtures';
import {
  apiJson,
  apiLogin,
  loginAsAdmin,
  dismissOnboardingIfPresent,
  getDeploymentEdition,
} from './helpers';

const UNIQUE_SUFFIX = Date.now().toString().slice(-6);
const MODEL_NAME = `e2e-model-${UNIQUE_SUFFIX}`;
const TAG = `e2e-model-${UNIQUE_SUFFIX}`;

test.describe('Model lifecycle journey', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('eleven-step model journey', async ({ page }) => {
    await page.goto('/models');
    await expect(page.getByRole('heading', { name: 'Model registry' })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByLabel('Search models')).toBeVisible();
    await expect(page.getByLabel('Include archived')).toBeVisible();

    await page.goto('/models/new');
    await expect(page.getByRole('heading', { name: 'Register model' })).toBeVisible();
    await page.getByLabel('Name *').fill(MODEL_NAME);
    await page.getByLabel('Description').fill('End-to-end test model');
    await page.getByLabel('Owner').fill('qa-team');
    const tagInput = page.getByPlaceholder('Type a tag and press Enter');
    await tagInput.fill(TAG);
    await tagInput.press('Enter');
    await expect(page.getByText(TAG)).toBeVisible();
    await page.getByLabel('Version').fill('1.0');
    await page.getByLabel('Framework').fill('pytest');
    await page.getByRole('button', { name: 'Register model' }).click();
    await expect(page).toHaveURL(/\/models\/[a-f0-9-]+$/, { timeout: 20_000 });
    await expect(page.getByRole('heading', { level: 1, name: MODEL_NAME })).toBeVisible();
    await expect(
      page.getByTestId('version-table').getByRole('cell', { name: '1.0', exact: true }),
    ).toBeVisible();

    await page.getByTestId('add-version').click();
    await page.getByLabel(/Version/).fill('1.1');
    await page.getByRole('dialog').getByRole('button', { name: 'Add version' }).click();
    await expect(
      page.getByTestId('version-table').getByRole('cell', { name: '1.1', exact: true }),
    ).toBeVisible({
      timeout: 10_000,
    });

    // Prefer upload content when the content editor is present.
    const upload = page.getByLabel('Kind Upload file');
    await expect(upload).toBeVisible({ timeout: 15_000 });
    await upload.check();
    await page.setInputFiles('input#cbe-file', {
      name: 'weights.bin',
      mimeType: 'application/octet-stream',
      buffer: Buffer.from('e2e-model-bytes'),
    });
    await page.getByRole('button', { name: 'Save content' }).click();
    await expect(page.getByRole('button', { name: 'Verify content' })).toBeVisible({ timeout: 20_000 });

    await page.getByRole('button', { name: 'Verify content' }).click();
    await expect(page.getByTestId('content-verify-status')).toBeVisible({ timeout: 20_000 });

    await page.getByLabel('Promote to published').click();
    await expect(page.getByLabel('Current stage: published')).toBeVisible({ timeout: 10_000 });

    await page.getByRole('link', { name: 'Edit' }).click();
    await page.getByLabel('Description').fill('E2E model updated');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('E2E model updated', { exact: true })).toBeVisible({ timeout: 15_000 });

    await page.goto('/models');
    const tagFilter = page.getByLabel('Filter by tag');
    if (await tagFilter.count()) {
      await tagFilter.fill(TAG);
    } else {
      await page.getByLabel('Search models').fill(MODEL_NAME);
    }
    await expect(page.getByTestId('asset-row-link').filter({ hasText: MODEL_NAME })).toBeVisible({
      timeout: 10_000,
    });

    await page.getByTestId('asset-row-link').filter({ hasText: MODEL_NAME }).click();
    await page.getByRole('button', { name: 'Archive' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Archive' }).click();
    await expect(page).toHaveURL(/\/models$/, { timeout: 15_000 });

    await page.goto('/admin/archive');
    const archivedRow = page.getByRole('row', { name: new RegExp(MODEL_NAME) });
    if (await archivedRow.count()) {
      await archivedRow.getByRole('button', { name: /restore/i }).click();
      await page.goto('/models');
      await page.getByLabel('Search models').fill(MODEL_NAME);
      await expect(page.getByTestId('asset-row-link').filter({ hasText: MODEL_NAME })).toBeVisible({
        timeout: 15_000,
      });
    } else {
      await expect(page.getByRole('heading', { level: 1, name: /^Archive$/i })).toBeVisible();
    }
  });

  test('model detail shows lineage panel when present', async ({ page, request }) => {
    // Self-seed so UI-005 cannot skip when the model list is empty (harness order).
    const token = await apiLogin(request);
    const suffix = `${Date.now()}-${test.info().parallelIndex}`;
    const source = await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', token, {
      name: `lineage-source-${suffix}`,
      tags: ['lineage-e2e'],
    });
    const target = await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', token, {
      name: `lineage-target-${suffix}`,
      tags: ['lineage-e2e'],
    });
    await apiJson(request, 'POST', '/api/v1/lineage/edges', token, {
      from_asset_type: 'model',
      from_asset_id: source.id,
      to_asset_type: 'model',
      to_asset_id: target.id,
      relation: 'derived_from',
    });

    await page.goto('/models');
    await page.getByLabel('Search models').fill(`lineage-source-${suffix}`);
    await page.getByRole('link', { name: `lineage-source-${suffix}`, exact: true }).click();
    await page.waitForURL(/\/models\/[a-f0-9-]+$/);
    await expect(page.getByTestId('lineage-panel-heading')).toBeVisible({ timeout: 15_000 });
    const explorer = page.getByRole('link', { name: 'Open lineage explorer' });
    if ((await getDeploymentEdition(request)) === 'enterprise') {
      await expect(explorer).toBeVisible();
    } else {
      await expect(explorer).toHaveCount(0);
      await expect(page.getByText(/lineage is available in the commercial edition/i)).toBeVisible();
    }
  });
});
