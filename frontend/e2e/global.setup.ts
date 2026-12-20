import type { FullConfig } from '@playwright/test';

/**
 * Fail fast with a readable message when the API or UI is unreachable.
 * Prefer the isolated test stack: ./scripts/test_stack.sh up && wait
 */
async function probe(url: string, label: string): Promise<void> {
  try {
    const res = await fetch(url, { signal: AbortSignal.timeout(15_000) });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    console.log(`[e2e setup] ${label} reachable at ${url}`);
  } catch (e) {
    const detail = e instanceof Error ? e.message : String(e);
    throw new Error(
      `[e2e setup] ${label} not reachable at ${url} (${detail}).\n` +
        `Start the enterprise test stack, then re-run:\n` +
        `  AHUB_TEST_EDITION=enterprise ./scripts/test_stack.sh up idp mail\n` +
        `  ./scripts/test_stack.sh wait idp mail\n` +
        `  cd frontend && PLAYWRIGHT_BASE_URL=http://localhost:19000 ` +
        `PLAYWRIGHT_API_URL=http://localhost:19001 ` +
        `E2E_ADMIN_PASSWORD=TestStackAdmin9! npx playwright test\n` +
        `  ./scripts/test_stack.sh down`,
    );
  }
}

async function globalSetup(_config: FullConfig) {
  const api = (process.env.PLAYWRIGHT_API_URL ?? 'http://localhost:19001').replace(/\/$/, '');
  const ui = (process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:19000').replace(/\/$/, '');
  await probe(`${api}/api/health`, 'API');
  await probe(ui, 'UI');
}

export default globalSetup;
