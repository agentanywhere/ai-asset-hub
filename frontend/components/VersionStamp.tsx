'use client';

import { useEffect, useState } from 'react';
import { api, type EditionInfo } from '@/lib/api';

/** Module-level cache so the dashboard shell and login do not each hit /edition twice. */
let editionPromise: Promise<EditionInfo | null> | null = null;

export function loadEditionOnce(): Promise<EditionInfo | null> {
  if (!editionPromise) {
    editionPromise = api.getEdition().catch(() => null);
  }
  return editionPromise;
}

/** Test helper: clear the cache between Playwright/Jest runs that stub /edition. */
export function resetEditionCache(): void {
  editionPromise = null;
}

/**
 * Small foot-of-page stamp. Product version comes from GET /api/v1/edition (APP_VERSION),
 * never from frontend/package.json. Styled against globals.css until Phase U4 tokens.
 */
export function VersionStamp({ className }: { className?: string }) {
  const [editionInfo, setEditionInfo] = useState<EditionInfo | null>(null);

  useEffect(() => {
    let cancelled = false;
    void loadEditionOnce().then((ed) => {
      if (!cancelled) setEditionInfo(ed);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const version = editionInfo?.version;
  const edition = editionInfo?.edition?.toLowerCase();
  if (!version || (edition !== 'community' && edition !== 'enterprise')) return null;
  const editionLabel = edition === 'enterprise' ? 'Enterprise' : 'Community';
  const classes = [
    'app-version',
    `app-version--${edition}`,
    className,
  ].filter(Boolean).join(' ');

  // No role="status" / aria-label: journey specs use getByRole('status') and
  // getByLabel(/Version/) for form fields; an always-on stamp must not steal those.
  return (
    <p
      className={classes}
      data-testid="app-version"
    >
      {version} · {editionLabel}
    </p>
  );
}
