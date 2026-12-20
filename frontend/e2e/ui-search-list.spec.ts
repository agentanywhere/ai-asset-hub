/**
 * Search, discover, list chrome (UI-002, UI-003, UI-040…045).
 */
import { test, expect } from './fixtures';
import { loginAsAdmin, dismissOnboardingIfPresent } from './helpers';

test.describe('Search and list UX', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('search page submits query (UI-002)', async ({ page }) => {
    await page.goto('/search');
    await expect(page.getByRole('heading', { level: 1, name: /search/i })).toBeVisible({
      timeout: 15_000,
    });
    const q = page.getByLabel('Search query');
    await q.fill('finance');
    await q.press('Enter');
    await expect(page).toHaveURL(/q=|search/i);
  });

  test('discover feeds render (UI-003)', async ({ page }) => {
    await page.goto('/discover');
    await expect(page.getByRole('heading', { level: 1, name: 'Discover' })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('search facets and semantic toggle (UI-040, UI-041)', async ({ page }) => {
    await page.goto('/search');
    await expect(page.getByTestId('search-facets')).toBeVisible({ timeout: 15_000 });
    const semantic = page.getByLabel('Semantic', { exact: true });
    await semantic.check();
    await expect(semantic).toBeChecked();
  });

  test('saved search persists (UI-042)', async ({ page }) => {
    await page.goto('/search?q=e2e-saved');
    const savedSearches = page.getByTestId('saved-searches');
    await expect(savedSearches).toBeVisible({ timeout: 15_000 });
    await savedSearches.getByRole('button', { name: 'Save current search' }).click();
    const name = `e2e-saved-${Date.now().toString().slice(-6)}`;
    await savedSearches.getByPlaceholder('Name for this search').fill(name);
    await savedSearches.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(savedSearches.getByRole('link', { name, exact: true })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('models tag filter, sort, pagination (UI-043…045)', async ({ page }) => {
    await page.goto('/models');
    const tag = page.getByLabel('Filter by tag');
    if (await tag.count()) {
      await tag.fill('e2e');
    }
    // Column is present; client list has no interactive sort control yet (API order).
    await expect(page.getByRole('columnheader', { name: 'Name', exact: true })).toBeVisible({
      timeout: 10_000,
    });
    await expect(page.getByRole('table')).toBeVisible();
    // Let the filter fetch settle so Pagination does not remount mid-click when
    // concurrent tag keystrokes race (total tipping above/below page size).
    await page.waitForLoadState('networkidle');
    const pagination = page.getByRole('navigation', { name: 'Pagination' });
    if ((await pagination.count()) > 0) {
      const next = pagination.getByRole('button', { name: 'Next page' });
      if (await next.isEnabled()) {
        await next.click();
        await expect(page.getByRole('table')).toBeVisible();
      }
    } else {
      // Empty next is acceptable when the catalogue fits one page.
      await expect(page.getByLabel('Search models')).toBeVisible();
    }
  });
});
