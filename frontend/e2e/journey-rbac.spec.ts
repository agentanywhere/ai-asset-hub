/**
 * RBAC viewer refusals + org assignment (UI-055 and plan journey-rbac).
 */
import { test, expect } from './fixtures';
import {
  apiJson,
  apiLogin,
  getDeploymentEdition,
  loginAs,
  loginAsAdmin,
  dismissOnboardingIfPresent,
} from './helpers';

const SUFFIX = Date.now().toString().slice(-6);

test.describe('RBAC viewer and org assignment', () => {
  test('viewer cannot reach create or admin routes', async ({ page, request }) => {
    const admin = await apiLogin(request);
    const email = `viewer-${SUFFIX}@example.com`;
    const password = 'ViewerPass123!';
    await apiJson(request, 'POST', '/api/v1/auth/register', admin, {
      email,
      password,
      role: 'viewer',
      full_name: 'E2E Viewer',
    });

    await loginAs(page, email, password);
    await page.goto('/models/new');
    await page.waitForLoadState('domcontentloaded');
    // Viewer must not successfully register: either redirected, form absent, or submit refused.
    const onLogin = page.url().includes('/login');
    const registerBtn = page.getByRole('button', { name: /register model|register|create/i });
    if (!onLogin && (await registerBtn.count())) {
      await page.getByLabel(/Name/).fill(`viewer-denied-${SUFFIX}`).catch(() => undefined);
      await registerBtn.click();
      await page.waitForTimeout(1500);
      const landed = /\/models\/[a-f0-9-]+$/.test(page.url());
      expect(landed).toBeFalsy();
    } else {
      expect(onLogin || !(await registerBtn.count())).toBeTruthy();
    }

    await page.goto('/admin/governance');
    await page.waitForLoadState('domcontentloaded');
    const blocked =
      page.url().includes('/login') ||
      (await page.getByText(/forbidden|not allowed|permission|admin only/i).count()) > 0 ||
      !(await page.getByRole('heading', { level: 1, name: /governance/i }).count());
    expect(blocked).toBeTruthy();
  });

  test('admin can open users/org assignment controls (UI-055)', async ({ page, request }) => {
    test.skip(
      (await getDeploymentEdition(request)) !== 'enterprise',
      'Requires Commercial Edition organization assignment APIs',
    );
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
    await page.goto('/admin/governance');
    await expect(page.getByRole('heading', { level: 1, name: /governance/i })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByTestId('governance-root')).toBeVisible();
    await expect(page.getByRole('heading', { level: 2, name: 'Organizations & users' })).toBeVisible();
  });
});
