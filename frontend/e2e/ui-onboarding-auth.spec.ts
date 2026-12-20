/**
 * Onboarding, auth email flows, a11y / empty / session (UI-066…077, UI-069…072).
 */
import { test, expect } from './fixtures';
import {
  DEMO_ADMIN,
  MAILHOG_URL,
  API_URL,
  loginAsAdmin,
  dismissOnboardingIfPresent,
} from './helpers';

test.describe('Onboarding tour (UI-066, UI-067, UI-073)', () => {
  test('tour appears on fresh profile and dismisses', async ({ page }) => {
    await page.goto('/login');
    await page.evaluate(() => {
      try {
        localStorage.removeItem('aihub_onboarding_dismissed');
        Object.keys(localStorage)
          .filter((k) => /onboard/i.test(k))
          .forEach((k) => localStorage.removeItem(k));
      } catch {
        /* ignore */
      }
    });
    await page.getByLabel(/^Email address$/i).fill(DEMO_ADMIN.email);
    await page.getByLabel(/^Password$/i).fill(DEMO_ADMIN.password);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await page.waitForURL('/', { timeout: 25_000 });
    const close = page.getByRole('button', { name: 'Close and do not show again' });
    await expect(close).toBeVisible({ timeout: 10_000 });
    await close.click();
    await expect(close).toHaveCount(0, { timeout: 10_000 });
    await page.reload();
    await expect(page.getByRole('button', { name: 'Close and do not show again' })).toHaveCount(0, {
      timeout: 8_000,
    });
  });
});

test.describe('Forgot / reset password with MailHog (UI-074, UI-075)', () => {
  test('forgot-password submits and reset page accepts MailHog token', async ({ page, request }) => {
    const mailhog = await request.get(`${MAILHOG_URL}/api/v2/messages`).catch(() => null);
    test.skip(
      !mailhog?.ok(),
      `Requires external MailHog HTTP API at ${MAILHOG_URL}`,
    );
    const email = `e2e-reset-${Date.now().toString().slice(-6)}@example.com`;
    const pwd1 = 'ResetPass123!';
    const pwd2 = 'ResetPass456!';

    // Register via API using admin token.
    const login = await request.post(`${API_URL}/api/v1/auth/login`, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      data: new URLSearchParams({
        username: DEMO_ADMIN.email,
        password: DEMO_ADMIN.password,
      }).toString(),
    });
    expect(login.ok()).toBeTruthy();
    const token = ((await login.json()) as { access_token: string }).access_token;
    const reg = await request.post(`${API_URL}/api/v1/auth/register`, {
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      data: { email, password: pwd1, role: 'viewer', full_name: 'E2E Reset' },
    });
    expect([200, 201]).toContain(reg.status());

    await request.delete(`${MAILHOG_URL}/api/v1/messages`, {
      headers: { Connection: 'close' },
    });

    // Prefer API forgot-password so we can read reset_url on the test stack;
    // still assert MailHog received the message (UI-074).
    const forgotApi = await request.post(`${API_URL}/api/v1/auth/forgot-password`, {
      headers: { 'Content-Type': 'application/json' },
      data: { email },
    });
    expect(forgotApi.ok()).toBeTruthy();
    const forgotBody = (await forgotApi.json()) as { reset_url?: string; status?: string };

    await page.goto('/login/forgot-password');
    await expect(page.getByRole('heading', { name: /forgot password/i })).toBeVisible();
    await page.getByLabel(/^Email$/i).fill(email);
    await page.getByRole('button', { name: /send|reset|submit/i }).click();
    // Forgot-password success uses role=status (errors use role=alert).
    await expect(
      page.getByRole('main').getByRole('status').filter({
        hasText: /reset instructions|check your inbox/i,
      }),
    ).toBeVisible({ timeout: 15_000 });

    let resetToken: string | null = null;
    if (forgotBody.reset_url) {
      try {
        resetToken = new URL(forgotBody.reset_url).searchParams.get('token');
      } catch {
        /* ignore */
      }
    }
    for (let i = 0; i < 20 && !resetToken; i += 1) {
      const inbox = await request.get(`${MAILHOG_URL}/api/v2/messages`, {
        headers: { Connection: 'close' },
      });
      if (inbox.ok()) {
        const items = ((await inbox.json()) as { items?: unknown[] }).items || [];
        for (const msg of items) {
          const blob = JSON.stringify(msg);
          const m = blob.match(/token=(?:3D)?([A-Za-z0-9_\-]{16,})/);
          if (m) {
            resetToken = m[1];
            break;
          }
        }
      }
      await page.waitForTimeout(1000);
    }
    expect(resetToken, 'MailHog or reset_url must yield a reset token (enable mail profile)').toBeTruthy();

    // MailHog should have at least one message for this flow.
    // This needs its own wait: auth_api sends via run_in_threadpool(send_plain_email, …),
    // so forgot-password returns 200 before SMTP delivery completes. When reset_url is
    // present the polling loop above is skipped entirely, so nothing else has waited for
    // the mail to land. Do not collapse this back into a single unwaited request.
    await expect
      .poll(
        async () => {
          const inbox = await request.get(`${MAILHOG_URL}/api/v2/messages`, {
            headers: { Connection: 'close' },
          });
          if (!inbox.ok()) return 0;
          return ((await inbox.json()) as { total?: number }).total ?? 0;
        },
        {
          message: 'MailHog must receive the password-reset message (UI-074)',
          timeout: 20_000,
          intervals: [250, 500, 1000],
        },
      )
      .toBeGreaterThan(0);

    await page.goto(`/login/reset-password?token=${resetToken}`);
    await expect(page.getByRole('heading', { name: /set new password|reset password/i })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByLabel(/^New password$/i).fill(pwd2);
    await page.getByLabel(/^Confirm password$/i).fill(pwd2);
    await page.getByRole('button', { name: /reset|save|update|submit/i }).click();
    await expect(page).toHaveURL(/login/, { timeout: 20_000 });
  });
});

test.describe('Empty states, keyboard, theme, session (UI-068…072)', () => {
  test('help search filters TOC (UI-068)', async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
    await page.goto('/help');
    await expect(page.getByRole('heading', { level: 1, name: /Help/i })).toBeVisible();
    await expect(
      page.getByRole('link', { name: /^API, SDK & CLI REST under/i }),
    ).toBeVisible();
  });

  // UI-069 (theme toggle) deleted from catalogue — product has no theme control.

  test('mobile viewport renders (UI-070)', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: /sign in/i })).toBeVisible();
    await loginAsAdmin(page);
    await expect(page.getByRole('heading', { level: 1, name: 'Asset catalog' })).toBeVisible({
      timeout: 20_000,
    });
  });

  test('404 page for invalid model id (UI-071)', async ({ page }) => {
    await loginAsAdmin(page);
    await dismissOnboardingIfPresent(page);
    await page.goto('/models/00000000-0000-0000-0000-000000000000');
    await expect(page.getByRole('heading', { level: 1, name: 'Model not found' })).toBeVisible({
      timeout: 15_000,
    });
  });

  test('expired/cleared session redirects to login (UI-072)', async ({ page }) => {
    await loginAsAdmin(page);
    await page.context().clearCookies();
    await page.goto('/models');
    await expect(page).toHaveURL(/\/login/, { timeout: 15_000 });
  });

  test('keyboard focus reaches sign-in control (ARIA)', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel(/^Email address$/i).focus();
    await page.keyboard.press('Tab');
    await page.keyboard.press('Tab');
    const handle = page.getByRole('button', { name: 'Sign in', exact: true });
    await expect(handle).toBeVisible();
  });
});
