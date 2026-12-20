/**
 * Phase 4 — Dataset lifecycle journey
 *
 * Prerequisites: full stack running (UI :9000, API :9001).
 * Run:
 *   PLAYWRIGHT_CHANNEL=chrome npm run test:e2e -- e2e/journey-dataset.spec.ts
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

const UNIQUE_SUFFIX = Date.now().toString().slice(-6);
const DATASET_NAME = `e2e-dataset-${UNIQUE_SUFFIX}`;

test.describe('Dataset lifecycle journey', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('navigate to dataset catalog', async ({ page }) => {
    await page.goto('/datasets');
    await expect(page.getByRole('heading', { name: 'Dataset catalog' })).toBeVisible({ timeout: 15_000 });
  });

  test('register a new dataset', async ({ page }) => {
    await page.goto('/datasets/new');
    await expect(page.getByRole('heading', { name: 'Register dataset' })).toBeVisible();

    await page.getByLabel('Name *').fill(DATASET_NAME);
    await page.getByLabel('Description').fill('E2E dataset');
    await page.getByLabel('Owner').fill('qa-team');

    // Add a tag
    const tagInput = page.getByPlaceholder('Type a tag and press Enter');
    await tagInput.fill('integration-test');
    await tagInput.press('Enter');
    await expect(page.getByText('integration-test')).toBeVisible();

    // Initial version
    await page.getByLabel(/^Version$/i).fill('1.0');
    await page.getByLabel(/^Type$/i).fill('tabular');
    await page.getByLabel(/^Format$/i).fill('csv');

    await page.getByRole('button', { name: 'Register dataset' }).click();
    await expect(page).toHaveURL(/\/datasets\/[a-f0-9-]+$/, { timeout: 20_000 });
    await expect(page.getByRole('heading', { level: 1, name: DATASET_NAME })).toBeVisible();
  });

  test('datasets list shows search and archived toggle', async ({ page }) => {
    await page.goto('/datasets');
    await expect(page.getByLabel('Search datasets')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByLabel('Include archived')).toBeVisible({ timeout: 10_000 });
  });

  test('dataset detail shows Add version button', async ({ page }) => {
    // Register a dataset first
    await page.goto('/datasets/new');
    await page.getByLabel('Name *').fill(`e2e-ds-actions-${UNIQUE_SUFFIX}`);
    await page.getByRole('button', { name: 'Register dataset' }).click();
    await page.waitForURL(/\/datasets\/[a-f0-9-]+$/, { timeout: 20_000 });

    // Check Add version button present
    await expect(page.getByTestId('add-version')).toBeVisible({ timeout: 10_000 });
  });

  test('dataset detail shows Archive button', async ({ page }) => {
    await page.goto('/datasets/new');
    await page.getByLabel('Name *').fill(`e2e-ds-archive-${UNIQUE_SUFFIX}`);
    await page.getByRole('button', { name: 'Register dataset' }).click();
    await page.waitForURL(/\/datasets\/[a-f0-9-]+$/, { timeout: 20_000 });

    await expect(page.getByRole('button', { name: 'Archive' })).toBeVisible({ timeout: 10_000 });
  });

  test('dataset detail Edit link leads to edit page', async ({ page }) => {
    await page.goto('/datasets/new');
    await page.getByLabel('Name *').fill(`e2e-ds-edit-${UNIQUE_SUFFIX}`);
    await page.getByRole('button', { name: 'Register dataset' }).click();
    await page.waitForURL(/\/datasets\/([a-f0-9-]+)$/, { timeout: 20_000 });
    const dsId = page.url().split('/').pop();

    await page.getByRole('link', { name: 'Edit' }).click();
    await expect(page).toHaveURL(`/datasets/${dsId}/edit`);
    await expect(page.getByRole('heading', { name: 'Edit dataset' })).toBeVisible({ timeout: 10_000 });
  });
});
