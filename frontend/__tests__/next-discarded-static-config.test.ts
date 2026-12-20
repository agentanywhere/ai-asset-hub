import fs from 'node:fs';
import path from 'node:path';

import { findDiscardedStaticConfig } from '../lib/next-discarded-static-config';

const FRONTEND_ROOT = path.join(__dirname, '..');

describe('discarded Next static-config gate', () => {
  it('fails on the 14.2.35 middleware warning that names the discarded field', () => {
    const log = [
      '  ▲ Next.js 14.2.35',
      '',
      " ⚠ Next.js can't recognize the exported `config` field in route \"/middleware\":",
      'Unknown identifier "MIDDLEWARE_MATCHER" at "config.matcher[0]".',
      'The default config will be used instead.',
      ' ✓ Compiled successfully',
    ].join('\n');
    const hit = findDiscardedStaticConfig(log);
    expect(hit).not.toBeNull();
    expect(hit?.excerpt).toContain('config.matcher[0]');
    expect(hit?.excerpt).toContain('MIDDLEWARE_MATCHER');
  });

  it('fails when Next discards runtime or preferredRegion the same way', () => {
    const runtime = findDiscardedStaticConfig(
      'Next.js can\'t recognize the exported `runtime` field in "app/page.tsx" as it was not assigned to a string literal.\nThe default runtime will be used instead.',
    );
    expect(runtime).not.toBeNull();
    expect(runtime?.excerpt).toContain('runtime');

    const regions = findDiscardedStaticConfig(
      'The `regions` config was ignored: config must be empty, a string or an array of strings. (middleware.ts)',
    );
    expect(regions).not.toBeNull();
  });

  it('does not fail a clean production build log', () => {
    const log = [
      '  ▲ Next.js 14.2.35',
      ' ✓ Compiled successfully',
      ' ✓ Linting and checking validity of types',
      ' ✓ Generating static pages (37/37)',
      ' ƒ Middleware                             26.4 kB',
    ].join('\n');
    expect(findDiscardedStaticConfig(log)).toBeNull();
  });

  it('is the Dockerfile RUN and the npm build script, not a host-only check', () => {
    const dockerfile = fs.readFileSync(path.join(FRONTEND_ROOT, 'Dockerfile'), 'utf8');
    const pkg = JSON.parse(fs.readFileSync(path.join(FRONTEND_ROOT, 'package.json'), 'utf8'));
    expect(dockerfile).toContain('RUN node scripts/next-build-assert-static-config.cjs');
    expect(pkg.scripts.build).toBe('node scripts/next-build-assert-static-config.cjs');
  });
});
