'use client';

/**
 * Honest custody indicator: whether the Hub holds the bytes or only a pointer.
 * Derived from content_kind + optional version.metadata.custody block.
 */
export type CustodyIndicatorInput = {
  content_kind?: string | null;
  storage_path?: string | null;
  external_uri?: string | null;
  endpoint_url?: string | null;
  metadata?: Record<string, unknown> | null;
};

function custodyBlock(meta: Record<string, unknown> | null | undefined): Record<string, unknown> {
  const raw = meta?.custody;
  return raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
}

export function resolveCustodyIndicator(input: CustodyIndicatorInput): {
  state: 'custody' | 'reference' | 'retrieving' | 'failed' | 'none';
  label: string;
  holdsBytes: boolean;
} {
  const kind = (input.content_kind || 'none').toLowerCase();
  const block = custodyBlock(input.metadata);
  const status = String(block.retrieval_status || '').toLowerCase();

  if (status === 'pending' || status === 'downloading' || status === 'uploading') {
    return { state: 'retrieving', label: 'Retrieving into Hub', holdsBytes: false };
  }
  if (status === 'failed') {
    return { state: 'failed', label: 'Retrieval failed', holdsBytes: false };
  }
  if (kind === 'uploaded' || input.storage_path) {
    return { state: 'custody', label: 'Hub holds bytes', holdsBytes: true };
  }
  if (kind === 'external_uri' || kind === 'endpoint' || kind === 'artifact_ref' || input.external_uri || input.endpoint_url) {
    return { state: 'reference', label: 'Reference only', holdsBytes: false };
  }
  return { state: 'none', label: 'No content', holdsBytes: false };
}

// Tokens only, no literal fallbacks. A `var(--token, #hex)` fallback is a light-theme
// colour that would paint under dark if the token were ever renamed or dropped, which is
// precisely the silent regression the U7 dark-mode guard exists to catch. All six tokens
// below carry `.dark` overrides in app/globals.css, `--bg-hover` and `--text-secondary`
// indirectly via `--muted` and `--secondary-foreground`.
const STYLES: Record<string, { background: string; color: string }> = {
  custody: { background: 'var(--status-approved-bg)', color: 'var(--status-approved-fg)' },
  reference: { background: 'var(--status-pending-bg)', color: 'var(--status-pending-fg)' },
  retrieving: { background: 'var(--bg-hover)', color: 'var(--text-secondary)' },
  failed: { background: 'var(--status-rejected-bg)', color: 'var(--status-rejected-fg)' },
  none: { background: 'var(--bg-hover)', color: 'var(--text-secondary)' },
};

export function CustodyIndicator({ version }: { version: CustodyIndicatorInput }) {
  const resolved = resolveCustodyIndicator(version);
  if (resolved.state === 'none') return null;
  const style = STYLES[resolved.state] ?? STYLES.none;
  return (
    <span
      data-testid="custody-indicator"
      data-custody-state={resolved.state}
      data-holds-bytes={resolved.holdsBytes ? 'true' : 'false'}
      aria-label={`Custody: ${resolved.label}`}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '0.35rem',
        padding: '0.15rem 0.55rem',
        borderRadius: '999px',
        fontSize: '0.75rem',
        fontWeight: 600,
        background: style.background,
        color: style.color,
        border: '1px solid color-mix(in srgb, currentColor 18%, transparent)',
        textTransform: 'none',
        whiteSpace: 'nowrap',
      }}
    >
      {resolved.label}
    </span>
  );
}
