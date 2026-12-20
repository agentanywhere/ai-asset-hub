import { test, expect } from './fixtures';

test.describe('Login rate limit UX', () => {
  test('six failed logins surface a readable too-many-attempts message', async ({ page }) => {
    await page.goto('/login');
    // Dedicated account so the demo admin is not locked for sibling suites.
    await page.getByLabel(/^Email address$/i).fill('rl-e2e-victim@example.com');
    const password = page.getByLabel(/^Password$/i);
    const signIn = page.getByRole('button', { name: 'Sign in', exact: true });
    const alert = page.getByRole('main').getByRole('alert');

    for (let i = 0; i < 6; i++) {
      await password.fill(`wrong-password-${i}`);
      await signIn.click();
      await expect(alert).toBeVisible({ timeout: 20_000 });
    }

    await expect(alert).toContainText(/too many attempts/i);
    await expect(alert).not.toContainText(/^429$/);
  });
});
