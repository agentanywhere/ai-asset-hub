/**
 * Proves the Tailwind utilities layer is live (U2b).
 * Throwaway @apply probe — not a product component.
 */
import postcss from 'postcss';
import tailwindcss from '@tailwindcss/postcss';
import path from 'node:path';

describe('Tailwind utilities layer', () => {
  it('emits display:flex from the utilities import (throwaway @apply probe)', async () => {
    const css = `
      @import "tailwindcss/theme" layer(theme);
      @import "tailwindcss/utilities" layer(utilities);
      .u2b-throwaway-probe { @apply flex gap-2; }
    `;
    const result = await postcss([tailwindcss()]).process(css, {
      from: path.join(__dirname, 'u2b-throwaway-probe.css'),
    });
    expect(result.css).toMatch(/display\s*:\s*flex/);
    // Confirm we did not pull preflight's universal border reset into the probe.
    expect(result.css).not.toMatch(/\*,\s*::before,\s*::after[^\{]*\{[^\}]*border:\s*0\s+solid/);
  });
});
