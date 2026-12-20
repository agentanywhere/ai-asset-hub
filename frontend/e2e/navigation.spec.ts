import { test, expect } from './fixtures';
import { getDeploymentEdition, loginAsAdmin } from './helpers';

test.describe('Post-login navigation (admin)', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
  });

  test('sidebar Models opens model registry', async ({ page }) => {
    await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: 'Models' }).click();
    await expect(page).toHaveURL(/\/models$/);
    await expect(page.getByRole('heading', { name: 'Model registry' })).toBeVisible();
  });

  test('sidebar Search opens global search', async ({ page }) => {
    await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: 'Search' }).click();
    await expect(page).toHaveURL(/\/search/);
    await expect(page.getByRole('heading', { name: 'Global asset search' })).toBeVisible();
  });

  test('sidebar Datasets opens dataset catalog', async ({ page }) => {
    await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: 'Datasets' }).click();
    await expect(page).toHaveURL(/\/datasets$/);
    await expect(page.getByRole('heading', { name: 'Dataset catalog' })).toBeVisible();
  });

  test('sidebar Modules opens internal modules hub', async ({ page }) => {
    await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: 'Modules' }).click();
    await expect(page).toHaveURL(/\/modules$/);
    await expect(page.getByRole('heading', { name: 'Internal modules' })).toBeVisible();
  });

  test('sidebar Governance opens governance', async ({ page, request }) => {
    test.skip(
      (await getDeploymentEdition(request)) === 'community',
      'Commercial governance UI is not installed in Community',
    );
    await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: 'Governance' }).click();
    await expect(page).toHaveURL(/\/admin\/governance/);
    await expect(page.getByRole('heading', { name: 'Governance' })).toBeVisible();
  });

  test('sidebar Audit log opens unified audit log', async ({ page }) => {
    await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: 'Audit log' }).click();
    await expect(page).toHaveURL(/\/admin\/audit/);
    await expect(page.getByRole('heading', { name: 'Unified audit log' })).toBeVisible();
  });

  test('Help link opens help center', async ({ page }) => {
    await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('link', { name: 'Help' }).click();
    await expect(page).toHaveURL(/\/help$/);
    await expect(page.getByRole('heading', { level: 1, name: /Help/i })).toBeVisible();
  });
});
