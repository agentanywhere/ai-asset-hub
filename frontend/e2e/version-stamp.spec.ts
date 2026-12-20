import { test, expect } from './fixtures';
import { loginAsAdmin } from './helpers';

test.describe('Release version stamp', () => {
  test('login stamp identifies the Community edition', async ({ page }) => {
    await page.route('**/api/v1/edition', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ edition: 'community', version: 'v0.7.0' }),
      }),
    );
    await page.goto('/login');
    const stamp = page.getByTestId('app-version');
    await expect(stamp).toBeVisible({ timeout: 15_000 });
    await expect(stamp).toHaveText('v0.7.0 · Community');
    await expect(stamp).toHaveClass(/app-version--community/);
  });

  test('authenticated stamp identifies the Enterprise edition', async ({ page }) => {
    await page.route('**/api/v1/edition', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ edition: 'enterprise', version: 'v0.7.0' }),
      }),
    );
    await loginAsAdmin(page);
    await page.goto('/');
    const stamp = page.getByTestId('app-version');
    await expect(stamp).toBeVisible({ timeout: 15_000 });
    await expect(stamp).toHaveText('v0.7.0 · Enterprise');
    await expect(stamp).toHaveClass(/app-version--enterprise/);
  });
});
