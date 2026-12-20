import { test, expect } from './fixtures';

/**
 * Routes that should load without auth (middleware redirects / to /login when no cookie).
 */
test.describe('Public / unauthenticated smoke', () => {
  test('login page loads without critical page errors', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: /sign in to your catalog/i })).toBeVisible();
    expect(errors, `page errors: ${errors.join('; ')}`).toHaveLength(0);
  });

  test('unauthenticated root redirects to login', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('heading', { name: /sign in to your catalog/i })).toBeVisible();
  });

  test('quickstart is reachable without signing in', async ({ page }) => {
    await page.goto('/quickstart');
    await expect(page).toHaveURL(/\/quickstart$/);
    await expect(page.getByTestId('quickstart-root')).toBeVisible();
    await expect(page.getByRole('heading', { name: /quick start/i })).toBeVisible();
    await expect(page.getByRole('link', { name: /back to sign in/i })).toBeVisible();
  });

  test('login page points at in-app quickstart, not private GitHub', async ({ page }) => {
    await page.goto('/login');
    const docs = page.locator('.login-docs');
    await expect(docs.getByRole('link', { name: /quick start/i })).toHaveAttribute('href', '/quickstart');
    await expect(docs.locator('a[href*="github.com"]')).toHaveCount(0);
  });
});
