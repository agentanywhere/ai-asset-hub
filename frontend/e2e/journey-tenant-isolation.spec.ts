/**
 * Tenant-isolation journey across two organisations.
 * Two organisations on the enterprise stack; neither sees the other's assets
 * in list, search or discovery.
 */
import { test, expect } from './fixtures';
import {
  apiJson,
  apiLogin,
  dismissOnboardingIfPresent,
  getDeploymentEdition,
  loginAs,
} from './helpers';

const SUFFIX = Date.now().toString().slice(-6);

test.describe('Tenant isolation journey', () => {
  test('two orgs cannot see each other assets in list/search/discover', async ({
    page,
    request,
  }) => {
    test.skip(
      (await getDeploymentEdition(request)) !== 'enterprise',
      'Requires Commercial Edition organization APIs and tenant isolation',
    );
    const adminToken = await apiLogin(request);

    const orgA = await apiJson<{ id: string; slug: string }>(
      request,
      'POST',
      '/api/v1/enterprise/organizations',
      adminToken,
      { name: `Org A ${SUFFIX}`, slug: `orga-${SUFFIX}` },
    );
    const orgB = await apiJson<{ id: string; slug: string }>(
      request,
      'POST',
      '/api/v1/enterprise/organizations',
      adminToken,
      { name: `Org B ${SUFFIX}`, slug: `orgb-${SUFFIX}` },
    );

    const emailA = `editor-a-${SUFFIX}@example.com`;
    const emailB = `editor-b-${SUFFIX}@example.com`;
    const password = 'TenantPass123!';

    const userA = await apiJson<{ id: string }>(request, 'POST', '/api/v1/auth/register', adminToken, {
      email: emailA,
      password,
      role: 'editor',
      full_name: 'Editor A',
      organization_id: orgA.id,
    });
    const userB = await apiJson<{ id: string }>(request, 'POST', '/api/v1/auth/register', adminToken, {
      email: emailB,
      password,
      role: 'editor',
      full_name: 'Editor B',
      organization_id: orgB.id,
    });
    // Belt-and-braces: enterprise patch if register ignored org historically.
    if (!userA.id || !userB.id) {
      throw new Error('register did not return user ids');
    }
    await apiJson(request, 'PATCH', `/api/v1/enterprise/users/${userA.id}`, adminToken, {
      organization_id: orgA.id,
    });
    await apiJson(request, 'PATCH', `/api/v1/enterprise/users/${userB.id}`, adminToken, {
      organization_id: orgB.id,
    });

    const tokenA = await apiLogin(request, emailA, password);
    const tokenB = await apiLogin(request, emailB, password);

    const nameA = `secret-a-${SUFFIX}`;
    const nameB = `secret-b-${SUFFIX}`;
    const publicNameB = `public-b-${SUFFIX}`;
    // Org membership on the JWT scopes assets; organization_id is not on ModelCreate.
    await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', tokenA, {
      name: nameA,
      tags: [`tenant-a-${SUFFIX}`],
    });
    const privateB = await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', tokenB, {
      name: nameB,
      tags: [`tenant-b-${SUFFIX}`],
    });
    const publicB = await apiJson<{ id: string }>(request, 'POST', '/api/v1/models', tokenB, {
      name: publicNameB,
      tags: [`tenant-public-${SUFFIX}`],
    });
    await apiJson(request, 'PATCH', `/api/v1/models/${publicB.id}`, adminToken, {
      is_public: true,
    });
    for (const [sortOrder, assetId] of [privateB.id, publicB.id].entries()) {
      await apiJson(request, 'POST', '/api/v1/discovery/featured', adminToken, {
        asset_type: 'model',
        asset_id: assetId,
        sort_order: sortOrder,
      });
    }

    await loginAs(page, emailA, password);
    await dismissOnboardingIfPresent(page);

    await page.goto('/models');
    await page.getByLabel('Search models').fill(nameA);
    await expect(page.getByRole('link', { name: nameA })).toBeVisible({ timeout: 15_000 });
    await page.getByLabel('Search models').fill(nameB);
    await expect(page.getByRole('link', { name: nameB })).toHaveCount(0, { timeout: 10_000 });

    await page.goto(`/search?q=${encodeURIComponent(nameB)}`);
    await expect(
      page.getByRole('table').getByRole('link', { name: nameB, exact: true }),
    ).toHaveCount(0, {
      timeout: 10_000,
    });

    await page.goto('/discover');
    await expect(page.getByRole('heading', { level: 1, name: 'Discover' })).toBeVisible({
      timeout: 15_000,
    });
    for (const feed of ['discovery-feed-recently-added', 'discovery-feed-featured']) {
      const panel = page.getByTestId(feed);
      await expect(panel.getByRole('link', { name: nameB, exact: true })).toHaveCount(0);
      await expect(panel.getByRole('link', { name: publicNameB, exact: true })).toBeVisible();
    }

    await page.context().clearCookies();
    await loginAs(page, emailB, password);

    await page.goto('/models');
    await page.getByLabel('Search models').fill(nameB);
    await expect(page.getByRole('link', { name: nameB, exact: true })).toBeVisible({ timeout: 15_000 });
    await page.getByLabel('Search models').fill(nameA);
    await expect(page.getByRole('link', { name: nameA, exact: true })).toHaveCount(0, { timeout: 10_000 });

    await page.goto(`/search?q=${encodeURIComponent(nameA)}`);
    await expect(
      page.getByRole('table').getByRole('link', { name: nameA, exact: true }),
    ).toHaveCount(0, {
      timeout: 10_000,
    });
  });
});
