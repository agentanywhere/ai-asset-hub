import { test, expect } from './fixtures';
import { API_URL, DEMO_ADMIN, loginAsAdmin } from './helpers';

test.describe('Login & session', () => {
  test('login page shows email, password, and sign-in', async ({ page }) => {
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: /sign in to your catalog/i })).toBeVisible();
    await expect(page.getByLabel(/^Email address$/i)).toBeVisible();
    await expect(page.getByLabel(/^Password$/i)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
  });

  test('login page does not publish hardcoded admin credential strings', async ({ page }) => {
    await page.goto('/login');
    const text = await page.getByTestId('login-root').innerText();
    expect(text).not.toContain('admin@localhost');
    expect(text).not.toContain('admin-change-me');
  });

  test('login page hides demo panel when edition supplies no demo_credentials', async ({
    page,
  }) => {
    // Fulfill without route.fetch: continuing an upstream fetch races Playwright teardown
    // ("Target page, context or browser has been closed") while still proving the UI
    // hides the panel when demo_credentials is null.
    await page.route('**/api/v1/edition**', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          edition: 'enterprise',
          version: 'dev',
          tenant_isolation_mode: 'organization',
          smtp_configured: false,
          frontend_base_url: 'http://localhost:19000',
          login_branding: {
            product_name: 'AI Asset Hub',
            tagline: 'test',
            sso_button_label: 'Sign in with SSO',
          },
          demo_credentials: null,
        }),
      });
    });
    await page.goto('/login');
    await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /use demo/i })).toHaveCount(0);
    await expect(page.getByTestId('login-demo')).toHaveCount(0);
    await page.unrouteAll({ behavior: 'ignoreErrors' });
  });

  test('community login does not request Commercial SSO configuration', async ({ page }) => {
    let commercialConfigRequests = 0;
    await page.route('**/api/v1/edition**', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          edition: 'community',
          version: 'dev',
          tenant_isolation_mode: 'off',
          smtp_configured: false,
          frontend_base_url: 'http://localhost:19000',
          login_branding: {
            product_name: null,
            tagline: null,
            sso_button_label: 'Sign in with SSO',
          },
          demo_credentials: null,
        }),
      });
    });
    for (const pattern of ['**/api/v1/auth/oidc/config**', '**/api/v1/auth/saml/config**']) {
      await page.route(pattern, async (route) => {
        commercialConfigRequests += 1;
        await route.fulfill({ status: 500, body: 'must not be requested' });
      });
    }

    await page.goto('/login');
    await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
    await page.waitForTimeout(500);
    expect(commercialConfigRequests).toBe(0);
    await page.unrouteAll({ behavior: 'ignoreErrors' });
  });

  test('Use demo fills fields from edition demo_credentials', async ({ page, request }) => {
    const edition = await request.get(`${API_URL}/api/v1/edition`);
    expect(edition.ok()).toBeTruthy();
    const body = (await edition.json()) as {
      demo_credentials?: { email: string; password: string } | null;
    };
    const demo = body.demo_credentials;
    expect(demo, 'test stack must enable DEMO_MODE with credentials').toBeTruthy();
    expect(demo!.email).toBeTruthy();
    expect(demo!.password).toBeTruthy();

    await page.goto('/login');
    await expect(page.getByTestId('login-demo')).toBeVisible({ timeout: 15_000 });
    await page.getByRole('button', { name: /use demo/i }).click();
    await expect(page.getByLabel(/^Email address$/i)).toHaveValue(demo!.email);
    await expect(page.getByLabel(/^Password$/i)).toHaveValue(demo!.password);
  });

  test('invalid password shows error alert', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel(/^Email address$/i).fill(DEMO_ADMIN.email);
    await page.getByLabel(/^Password$/i).fill('definitely-not-the-admin-password');
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await expect(page.getByRole('alert')).toBeVisible({ timeout: 20_000 });
  });

  test('admin signs in with explicit credentials', async ({ page }) => {
    await loginAsAdmin(page);
    await expect(page.getByRole('heading', { name: 'Asset catalog', exact: true })).toBeVisible({
      timeout: 20_000,
    });
  });

  test('forgot password link navigates to reset request page', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('link', { name: /forgot/i }).click();
    await expect(page).toHaveURL(/\/login\/forgot-password/);
    await expect(page.getByRole('heading', { name: 'Forgot password' })).toBeVisible();
  });

  test('forgot-password reports when SMTP is not configured', async ({ page }) => {
    await page.route('**/api/v1/edition**', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          edition: 'enterprise',
          version: 'dev',
          tenant_isolation_mode: 'organization',
          smtp_configured: false,
          frontend_base_url: 'http://localhost:19000',
          login_branding: null,
          demo_credentials: null,
        }),
      });
    });
    await page.goto('/login/forgot-password');
    await expect(page.getByRole('status')).toContainText('SMTP is not configured');
  });

  test('login branding and configurable OIDC label come from APIs', async ({ page }) => {
    await page.route('**/api/v1/edition**', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          edition: 'enterprise',
          version: '4.2.0-test',
          tenant_isolation_mode: 'organization',
          smtp_configured: true,
          frontend_base_url: 'http://localhost:19000',
          login_branding: {
            product_name: 'Regulated Model Registry',
            tagline: 'Trusted assets for regulated teams',
            sso_button_label: 'Continue with Corporate SSO',
          },
          demo_credentials: null,
        }),
      });
    });
    await page.route('**/api/v1/auth/oidc/config', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          enabled: true,
          organization_login_supported: false,
          sso_button_label: 'OIDC fallback label',
        }),
      });
    });
    await page.route('**/api/v1/auth/saml/config', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ enabled: false, organization_login_supported: false }),
      });
    });

    await page.goto('/login');
    await expect(page.getByRole('heading', { name: 'Regulated Model Registry' })).toBeVisible();
    await expect(page.getByText('Trusted assets for regulated teams', { exact: true })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Continue with Corporate SSO' })).toBeVisible();
    await expect(page.getByTestId('app-version')).toContainText('4.2.0-test');
  });
});
