import { expect, test } from '@playwright/test';
import { UI_URL } from './helpers';

type HubKey = { kid?: unknown; dev?: unknown };
type HubKeysDocument = { keys?: unknown };

const expectedKid = process.env.E2E_EXPECTED_HUB_KID ?? 'hub-aihub-test-2026';

function assertHubKeys(
  status: number,
  contentType: string,
  location: string | undefined,
  body: string,
): void {
  expect(status, 'hub-keys must return HTTP 200').toBe(200);
  expect(location, 'hub-keys must be a rewrite, not a redirect').toBeUndefined();
  expect(contentType.toLowerCase(), 'hub-keys response must not be HTML').not.toContain(
    'text/html',
  );
  expect(body.trimStart().toLowerCase(), 'hub-keys response must not be the SPA HTML').not.toMatch(
    /^(<!doctype html|<html)/,
  );
  const document = JSON.parse(body) as HubKeysDocument;
  expect(Array.isArray(document.keys), 'hub-keys keys must be an array').toBeTruthy();
  const keys = document.keys as HubKey[];
  expect(keys.length, 'hub-keys key list must not be empty').toBeGreaterThan(0);
  const kids = keys.map((entry) => String(entry.kid ?? ''));
  expect(
    keys.some(
      (entry) =>
        entry.dev === true ||
        String(entry.kid ?? '').startsWith('hub-dev-'),
    ),
    'hub-keys must not publish a generated development kid',
  ).toBeFalsy();
  expect(kids, 'hub-keys must publish the configured kid').toContain(expectedKid);
}

test('auth middleware live routes keep only public paths open', async ({ page, request }) => {
  if (process.env.HUB_KEYS_CONTROL_RESPONSE) {
    test.skip();
  }

  const wellKnown = await request.get(
    `${UI_URL}/.well-known/pre-release-tidy-probe.txt`,
    { maxRedirects: 0 },
  );
  expect(wellKnown.status(), 'fabricated well-known content must be served').toBe(200);
  expect(
    wellKnown.headers().location,
    'a new well-known URL must not redirect to /login',
  ).toBeUndefined();
  expect(await wellKnown.text()).toBe('pre-release-tidy-probe\n');

  await page.goto(`${UI_URL}/login`);
  await expect(page.getByRole('heading', { name: /sign in to your catalog/i })).toBeVisible();

  const models = await request.get(`${UI_URL}/models`, {
    maxRedirects: 0,
  });
  expect(models.status(), 'private app route must redirect without auth').toBe(307);
  expect(models.headers().location).toBe('/login');
});

test('public-origin Hub keys are JSON and configured (CS-013)', async ({ request }) => {
  const control = process.env.HUB_KEYS_CONTROL_RESPONSE;
  if (control === 'html') {
    assertHubKeys(200, 'text/html', undefined, '<!doctype html><html>SPA</html>');
    return;
  }
  if (control === 'empty') {
    assertHubKeys(200, 'application/json', undefined, '{"keys":[]}');
    return;
  }
  if (control === 'generated') {
    assertHubKeys(
      200,
      'application/json',
      undefined,
      '{"keys":[{"kid":"hub-dev-control","dev":true}]}',
    );
    return;
  }

  const response = await request.get(`${UI_URL}/.well-known/hub-keys`, {
    maxRedirects: 0,
  });
  assertHubKeys(
    response.status(),
    response.headers()['content-type'] ?? '',
    response.headers().location,
    await response.text(),
  );
});
