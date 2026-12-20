import { test as base, expect } from '@playwright/test';

/**
 * Shared Playwright fixture. Auto-accepts native window.confirm / alert / prompt
 * dialogs so revoke / delete / SCIM actions actually run. Playwright's default is
 * to dismiss, which returns false from confirm() and skips the action.
 */
export const test = base.extend({
  page: async ({ page }, use) => {
    page.on('dialog', (d) => {
      void d.accept();
    });
    await use(page);
  },
});

export { expect };
