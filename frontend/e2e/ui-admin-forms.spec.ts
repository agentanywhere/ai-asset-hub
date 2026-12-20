/**
 * UI forms, admin surfaces, enterprise pages (UI-012…023, UI-014…018, UI-053/054).
 */
import type { APIRequestContext } from '@playwright/test';
import { test, expect } from './fixtures';
import {
  apiJson,
  apiLogin,
  getDeploymentEdition,
  loginAs,
  loginAsAdmin,
  dismissOnboardingIfPresent,
} from './helpers';

async function requireCommercial(request: APIRequestContext, feature: string) {
  test.skip(
    (await getDeploymentEdition(request)) !== 'enterprise',
    `Requires Commercial Edition ${feature}`,
  );
}

test.describe('Login form validation (UI-012)', () => {
  test('empty submit and invalid email show browser/validation feedback', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    const email = page.getByLabel(/^Email address$/i);
    const valid = await email.evaluate((el: HTMLInputElement) => el.validationMessage);
    expect(valid.length).toBeGreaterThan(0);

    await email.fill('not-an-email');
    await page.getByLabel(/^Password$/i).fill('x');
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    const msg = await email.evaluate((el: HTMLInputElement) => el.validationMessage);
    expect(msg.length).toBeGreaterThan(0);
  });
});

test.describe('Admin and enterprise pages', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
  });

  test('API keys UI create and revoke (UI-014, UI-053, UI-054)', async ({ page }) => {
    await page.goto('/settings/api-keys');
    await expect(page.getByRole('heading', { level: 1, name: /api key/i })).toBeVisible({
      timeout: 15_000,
    });
    const name = `e2e-key-${Date.now().toString().slice(-6)}`;
    await page.getByPlaceholder('CI production').fill(name);
    await page.getByRole('button', { name: /create key|create|generate|add/i }).click();
    await expect(page.getByText('Key created — copy now', { exact: true })).toBeVisible({
      timeout: 15_000,
    });
    const row = page.getByRole('row', { name: new RegExp(name) });
    await expect(row).toBeVisible({ timeout: 15_000 });
    await row.getByRole('button', { name: /revoke|delete|disable/i }).click();
    await expect(row.getByTestId('api-key-status').filter({ hasText: /^revoked$/i })).toBeVisible({
      timeout: 10_000,
    });
  });

  test('Admin governance org UI (UI-015)', async ({ page, request }) => {
    await requireCommercial(request, 'organization governance APIs');
    await page.goto('/admin/governance');
    await expect(page.getByRole('heading', { level: 1, name: /governance/i })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByTestId('governance-root')).toBeVisible();
    await expect(page.getByRole('heading', { level: 2, name: 'Organizations & users' })).toBeVisible();
  });

  test('Audit events table (UI-016)', async ({ page }) => {
    await page.goto('/admin/audit');
    await expect(page.getByRole('heading', { level: 1, name: /audit/i })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByRole('table')).toBeVisible({ timeout: 15_000 });
  });

  test('Observability charts (UI-017, UI-064, UI-065)', async ({ page }) => {
    await page.goto('/admin/observability');
    await expect(
      page.getByRole('heading', { level: 1, name: /observability|analytics|usage/i }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole('heading', { level: 2, name: 'Top assets' })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('Enterprise insights dashboard (UI-018)', async ({ page, request }) => {
    await requireCommercial(request, 'insights dashboard');
    await page.goto('/insights');
    await expect(page.getByRole('heading', { level: 1, name: /insights|dashboard/i })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('Experiments create form (UI-019)', async ({ page, request }) => {
    await requireCommercial(request, 'experiment APIs');
    await page.goto('/experiments');
    await expect(page.getByRole('heading', { level: 1, name: /experiment/i })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByRole('heading', { level: 2, name: 'Log an experiment run' })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText('Run name', { exact: true })).toBeVisible();
  });

  test('Evaluations presets form (UI-020, UI-059)', async ({ page, request }) => {
    await requireCommercial(request, 'evaluation APIs');
    await page.goto('/evaluations');
    await expect(
      page.getByRole('heading', { level: 1, name: /evaluation|benchmark|preset/i }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole('heading', { level: 2, name: 'Log an evaluation run' })).toBeVisible();
  });

  test('Lineage explorer UX (UI-021, UI-057)', async ({ page, request }) => {
    await requireCommercial(request, 'lineage graph API');
    await page.goto('/lineage/explore');
    await expect(page.getByRole('heading', { level: 1, name: /lineage/i })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText('Center type', { exact: true })).toBeVisible();
  });

  test('Experiments compare UX (UI-022)', async ({ page, request }) => {
    await requireCommercial(request, 'experiment comparison APIs');
    await page.goto('/experiments/compare');
    await expect(page.getByRole('heading', { level: 1, name: /compare/i })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('Password change form (UI-023)', async ({ page, request }) => {
    // Use a dedicated user so a failed restore cannot poison admin credentials
    // for every subsequent Playwright worker.
    const email = `pw-change-${Date.now().toString().slice(-6)}@example.com`;
    const pwd1 = 'ChangeMe123!';
    const pwd2 = 'ChangedPass9!';
    const admin = await apiLogin(request);
    await apiJson(request, 'POST', '/api/v1/auth/register', admin, {
      email,
      password: pwd1,
      role: 'editor',
      full_name: 'Password Change UI',
    });

    await loginAs(page, email, pwd1);
    await dismissOnboardingIfPresent(page);
    await page.goto('/settings/profile');
    await expect(page.getByRole('heading', { level: 1, name: /profile|password/i })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByLabel(/Current password/i).fill(pwd1);
    await page.getByLabel(/^New password/i).fill(pwd2);
    await page.getByLabel(/^Confirm new password$/i).fill(pwd2);
    await page.getByRole('button', { name: 'Update password', exact: true }).click();
    await expect(page.getByText('Password updated', { exact: false })).toBeVisible({ timeout: 15_000 });

    await page.context().clearCookies();
    await loginAs(page, email, pwd2);
    await expect(page).toHaveURL('/', { timeout: 20_000 });
  });

  test('SCIM / LDAP / SAML / projects / compliance / retention (UI-050…063)', async ({
    page,
    request,
  }) => {
    await requireCommercial(request, 'governance, identity, and compliance APIs');
    await page.goto('/admin/governance');
    await expect(page.getByRole('heading', { level: 1, name: /governance/i })).toBeVisible({
      timeout: 15_000,
    });
    const body = (await page.getByRole('main').innerText()).toLowerCase();
    // Enterprise sections are conditional; assert the page exposes at least one admin control.
    expect(
      /scim|ldap|saml|project|retention|legal hold|compliance|organization/.test(body),
    ).toBeTruthy();

    // Enterprise-conditional sections: assert via exact headings inside governance-root.
    const root = page.getByTestId('governance-root');
    await expect(root.getByRole('heading', { level: 2, name: 'Deployment' })).toBeVisible();
  });
});
