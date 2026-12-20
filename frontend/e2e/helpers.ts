import type { APIRequestContext, Page } from '@playwright/test';

/**
 * Defaults prefer the isolated test stack (`scripts/test_stack.sh`):
 * UI :19000, API :19001, admin password TestStackAdmin9!.
 * Override with E2E_* / PLAYWRIGHT_* for other environments.
 */
export const DEMO_ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? 'admin@localhost',
  password: process.env.E2E_ADMIN_PASSWORD ?? 'TestStackAdmin9!',
};

export const API_URL = (
  process.env.PLAYWRIGHT_API_URL ??
  process.env.AHUB_BASE_URL ??
  'http://localhost:19001'
).replace(/\/$/, '');

export const UI_URL = (
  process.env.PLAYWRIGHT_BASE_URL ??
  process.env.AHUB_UI_URL ??
  'http://localhost:19000'
).replace(/\/$/, '');

export const MAILHOG_URL = (
  process.env.AHUB_MAILHOG_URL ?? 'http://localhost:18025'
).replace(/\/$/, '');

export async function getDeploymentEdition(
  request: APIRequestContext,
): Promise<'community' | 'enterprise'> {
  const response = await request.get(`${API_URL}/api/v1/edition`);
  if (!response.ok()) {
    throw new Error(`Edition probe failed HTTP ${response.status()}: ${await response.text()}`);
  }
  const payload = (await response.json()) as { edition?: string };
  if (payload.edition !== 'community' && payload.edition !== 'enterprise') {
    throw new Error(`Edition probe returned unexpected edition ${String(payload.edition)}`);
  }
  return payload.edition;
}

/** First-login onboarding modal blocks sidebar clicks until dismissed. */
export async function dismissOnboardingIfPresent(page: Page) {
  const close = page.getByRole('button', { name: 'Close and do not show again' });
  try {
    await close.click({ timeout: 4000 });
    await page.getByTestId('onboarding-backdrop').waitFor({ state: 'detached', timeout: 5000 });
  } catch {
    /* modal not shown (already dismissed in storage) */
  }
}

export async function loginAsAdmin(page: Page) {
  await page.goto('/login');
  await page.getByLabel(/^Email address$/i).fill(DEMO_ADMIN.email);
  await page.getByLabel(/^Password$/i).fill(DEMO_ADMIN.password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.waitForURL('/', { timeout: 25_000 });
  await dismissOnboardingIfPresent(page);
}

export async function loginWithDemoButton(page: Page) {
  await page.goto('/login');
  await page.getByRole('button', { name: /use demo/i }).click();
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.waitForURL('/', { timeout: 25_000 });
  await dismissOnboardingIfPresent(page);
}

export async function loginAs(
  page: Page,
  email: string,
  password: string,
): Promise<void> {
  await page.goto('/login');
  await page.getByLabel(/^Email address$/i).fill(email);
  await page.getByLabel(/^Password$/i).fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.waitForURL('/', { timeout: 25_000 });
  await dismissOnboardingIfPresent(page);
}

/** OAuth2 password login against the API; returns Bearer token. */
export async function apiLogin(
  request: APIRequestContext,
  email = DEMO_ADMIN.email,
  password = DEMO_ADMIN.password,
): Promise<string> {
  const body = new URLSearchParams({
    username: email,
    password,
  });
  const res = await request.post(`${API_URL}/api/v1/auth/login`, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    data: body.toString(),
  });
  if (!res.ok()) {
    throw new Error(`API login failed HTTP ${res.status()}: ${await res.text()}`);
  }
  const json = (await res.json()) as { access_token?: string };
  if (!json.access_token) {
    throw new Error('API login response missing access_token');
  }
  return json.access_token;
}

export async function apiJson<T>(
  request: APIRequestContext,
  method: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE',
  path: string,
  token: string,
  data?: unknown,
): Promise<T> {
  const res = await request.fetch(`${API_URL}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(data !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    data: data !== undefined ? JSON.stringify(data) : undefined,
  });
  if (!res.ok()) {
    throw new Error(`${method} ${path} -> ${res.status()}: ${(await res.text()).slice(0, 240)}`);
  }
  if (res.status() === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}
