/**
 * Asset detail pages opened by link or refreshed, in the default dark theme.
 *
 * The browser runs in a locale and time zone that differ from the server's, so
 * any client component that formats a date with the runtime's own settings
 * renders different text on each side. React then discards the server markup and
 * renders the document again, which drops the `dark` class that the bootstrap
 * script put on `<html>`.
 */
import { test, expect } from './fixtures';
import { apiJson, apiLogin, loginAsAdmin } from './helpers';

const SUFFIX = Date.now().toString().slice(-6);

// Versions are added in a second request, which every versioned family accepts.
// Applications already hold a 1.0 at that point.
const FAMILIES: { family: string; body?: Record<string, unknown>; version?: Record<string, unknown> }[] = [
  { family: 'models', version: { version: '2.0' } },
  { family: 'datasets', version: { version: '2.0' } },
  { family: 'prompts', version: { version: '2.0', template: 'hello {{name}}' } },
  { family: 'applications', version: { version: '2.0' } },
  { family: 'tools', version: { version: '2.0' } },
  { family: 'artifacts', body: { type: 'weights' } },
  { family: 'modules' },
];

// Development builds say "hydrat…"; production builds print a minified code.
const HYDRATION_ERROR = /hydrat|did not match|Minified React error #(418|419|421|422|423|425)\b/i;

test.use({ locale: 'en-GB', timezoneId: 'Asia/Kolkata' });

test.describe('Detail pages on a direct load', () => {
  for (const { family, body, version } of FAMILIES) {
    test(`${family} detail stays dark and hydrates cleanly`, async ({ page, request }) => {
      const token = await apiLogin(request);
      const name = `direct-load-${family}-${SUFFIX}`;
      const asset = await apiJson<{ id: string }>(request, 'POST', `/api/v1/${family}`, token, {
        name,
        ...body,
      });
      if (version) {
        await apiJson(request, 'POST', `/api/v1/${family}/${asset.id}/versions`, token, version);
      }

      await loginAsAdmin(page);
      const hydrationErrors: string[] = [];
      page.on('console', (msg) => {
        if (msg.type() === 'error' && HYDRATION_ERROR.test(msg.text())) hydrationErrors.push(msg.text());
      });
      page.on('pageerror', (err) => {
        if (HYDRATION_ERROR.test(String(err))) hydrationErrors.push(String(err));
      });

      for (const load of [() => page.goto(`/${family}/${asset.id}`), () => page.reload()]) {
        await load();
        await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
        // Client components fetch from effects, so a quiet network means
        // hydration has finished.
        await page.waitForLoadState('networkidle');
        expect(hydrationErrors).toEqual([]);
        await expect(page.locator('html')).toHaveClass(/(^|\s)dark(\s|$)/);
        if (version) {
          await expect(page.getByTestId('version-table').locator('time').first()).toHaveText(
            /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC$/,
          );
        }
      }
    });
  }

  test('version buttons are legible in dark mode', async ({ page, request }) => {
    const token = await apiLogin(request);
    const model = await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', token, {
      name: `direct-load-buttons-${SUFFIX}`,
      initial_version: { version: '1.0' },
    });
    await loginAsAdmin(page);
    await page.goto(`/models/${model.id}`);

    const foreground = await page.locator('body').evaluate((el) => getComputedStyle(el).color);
    await expect(page.getByRole('button', { name: 'Verify content' })).toHaveCSS('color', foreground);
    const del = page.getByRole('button', { name: 'Delete draft version 1.0' });
    const padding = await del.evaluate((el) => parseFloat(getComputedStyle(el).paddingLeft));
    expect(padding).toBeGreaterThanOrEqual(8);
  });
});
