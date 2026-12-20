import { defineConfig, devices } from '@playwright/test';

/**
 * UI E2E — prefer the isolated enterprise test stack:
 *   AHUB_TEST_EDITION=enterprise ./scripts/test_stack.sh up idp mail
 *   ./scripts/test_stack.sh wait idp mail
 *   UI http://localhost:19000  API http://localhost:19001
 *
 * Env:
 *   PLAYWRIGHT_BASE_URL   (default http://localhost:19000)
 *   PLAYWRIGHT_API_URL    (default http://localhost:19001)
 *   E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD (default admin@localhost / TestStackAdmin9!)
 */
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:19000';
// Two or more workers leave a playwright/lib/common/process.js child waiting in
// kevent after every test has passed, so the runner never writes JUnit. One
// worker exits. PLAYWRIGHT_WORKERS still overrides for experiments; do not set
// it above 1 on CI or in a release battery.
const workers = Number(process.env.PLAYWRIGHT_WORKERS ?? 1);

export default defineConfig({
  globalSetup: './e2e/global.setup.ts',
  globalTeardown: './e2e/global.teardown.ts',
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [
    ['./e2e/teardown-watchdog-reporter.ts'],
    ['list'],
    ['html', { open: 'never', outputFolder: 'playwright-report' }],
    ['json', { outputFile: 'playwright-report/results.json' }],
    ['junit', { outputFile: 'playwright-report/junit.xml' }],
  ],
  use: {
    baseURL,
    channel: process.env.PLAYWRIGHT_CHANNEL as 'chrome' | 'msedge' | undefined,
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [
    {
      // Keep the pixel gate in its own project so viewport and route fixtures do
      // not share a worker with the journeys. That split does not fix the
      // two-worker dispatcher hang; workers defaults to 1 for that reason.
      name: 'visual-chrome',
      testMatch: /visual-regression\.spec\.ts/,
      fullyParallel: false,
      use: { ...devices['Desktop Chrome'] },
    },
    {
      name: 'chromium',
      testIgnore: /visual-regression\.spec\.ts/,
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
