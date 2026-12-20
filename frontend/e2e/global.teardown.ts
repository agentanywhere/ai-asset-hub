/**
 * Optional hang injection for the teardown watchdog. Default is a no-op.
 * Set AHUB_PLAYWRIGHT_HANG_AFTER_TESTS=1 to block forever after every test has
 * finished; the teardown reporter must then fail non-zero within the grace
 * period. Do not set this in CI or release batteries.
 */
export default async function globalTeardown(): Promise<void> {
  if (process.env.AHUB_PLAYWRIGHT_HANG_AFTER_TESTS === '1') {
    console.error(
      'AHUB_PLAYWRIGHT_HANG_AFTER_TESTS=1: global teardown is blocking forever (watchdog proof).',
    );
    await new Promise<void>(() => undefined);
  }
}
