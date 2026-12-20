/**
 * Custody indicator: Hub holds bytes vs reference-only.
 */
import { test, expect } from './fixtures';
import { loginAsAdmin } from './helpers';

test.describe('custody indicator', () => {
  test('shows Hub holds bytes for uploaded content and Reference only for URI', async ({
    page,
    request,
  }) => {
    await loginAsAdmin(page);
    const suffix = Date.now().toString(36);

    // Create two models via API with distinct content kinds.
    const login = await request.post('/api/v1/auth/login', {
      form: {
        username: process.env.E2E_ADMIN_EMAIL || 'admin@localhost',
        password: process.env.E2E_ADMIN_PASSWORD || 'TestStackAdmin9!',
      },
    });
    expect(login.ok()).toBeTruthy();
    const token = (await login.json()).access_token;
    const auth = { Authorization: `Bearer ${token}` };

    const custodyModel = await request.post('/api/v1/models', {
      headers: auth,
      data: { name: `cust-hold-${suffix}`, description: 'custody indicator' },
    });
    expect(custodyModel.ok()).toBeTruthy();
    const custodyId = (await custodyModel.json()).id;
    const custodyVer = await request.post(`/api/v1/models/${custodyId}/versions`, {
      headers: auth,
      data: { version: '1.0.0' },
    });
    expect(custodyVer.ok()).toBeTruthy();
    const custodyVid = (await custodyVer.json()).id;
    const upload = await request.post(
      `/api/v1/models/${custodyId}/versions/${custodyVid}/content/upload?replace=false`,
      {
        headers: auth,
        multipart: {
          file: {
            name: 'weights.bin',
            mimeType: 'application/octet-stream',
            buffer: Buffer.from('hub-holds-these-bytes'),
          },
        },
      },
    );
    expect(upload.ok()).toBeTruthy();

    const refModel = await request.post('/api/v1/models', {
      headers: auth,
      data: { name: `cust-ref-${suffix}`, description: 'reference indicator' },
    });
    expect(refModel.ok()).toBeTruthy();
    const refId = (await refModel.json()).id;
    const refVer = await request.post(`/api/v1/models/${refId}/versions`, {
      headers: auth,
      data: { version: '1.0.0' },
    });
    expect(refVer.ok()).toBeTruthy();
    const refVid = (await refVer.json()).id;
    const attached = await request.post(
      `/api/v1/models/${refId}/versions/${refVid}/content/external-uri?replace=false`,
      {
        headers: auth,
        data: {
          uri: 's3://bucket/weights.bin',
          custody_mode: 'reference',
        },
      },
    );
    expect(attached.ok()).toBeTruthy();

    await page.goto(`/models/${custodyId}`);
    await expect(page.getByTestId('custody-indicator')).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId('custody-indicator')).toHaveAttribute(
      'data-custody-state',
      'custody',
    );
    await expect(page.getByTestId('custody-indicator')).toHaveText('Hub holds bytes');

    await page.goto(`/models/${refId}`);
    await expect(page.getByTestId('custody-indicator')).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId('custody-indicator')).toHaveAttribute(
      'data-custody-state',
      'reference',
    );
    await expect(page.getByTestId('custody-indicator')).toHaveText('Reference only');
  });
});
