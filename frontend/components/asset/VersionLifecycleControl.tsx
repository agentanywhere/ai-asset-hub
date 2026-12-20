'use client';

import { useState } from 'react';

type LifecycleStage = 'draft' | 'published' | 'deprecated' | 'retired';

const TRANSITIONS: Record<LifecycleStage, LifecycleStage[]> = {
  draft: ['published'],
  published: ['deprecated'],
  deprecated: ['retired', 'published'],
  retired: [],
};

const STAGE_STYLES: Record<LifecycleStage, { bg: string; color: string }> = {
  draft: { bg: 'var(--lifecycle-draft-bg)', color: 'var(--lifecycle-draft-fg)' },
  published: { bg: 'var(--lifecycle-published-bg)', color: 'var(--lifecycle-published-fg)' },
  deprecated: { bg: 'var(--lifecycle-deprecated-bg)', color: 'var(--lifecycle-deprecated-fg)' },
  retired: { bg: 'var(--lifecycle-retired-bg)', color: 'var(--lifecycle-retired-fg)' },
};

function normalizeStage(stage: string): LifecycleStage {
  const s = (stage || 'draft').toLowerCase();
  if (s === 'draft' || s === 'published' || s === 'deprecated' || s === 'retired') return s;
  // Legacy UI labels → backend statuses
  if (s === 'development' || s === 'staging') return 'draft';
  if (s === 'production') return 'published';
  return 'draft';
}

type VersionLifecycleControlProps = {
  stage: LifecycleStage | string;
  versionLabel: string;
  onTransition?: (newStage: LifecycleStage) => Promise<void>;
  readOnly?: boolean;
};

export function VersionLifecycleControl({ stage, versionLabel, onTransition, readOnly }: VersionLifecycleControlProps) {
  const [loading, setLoading] = useState('');
  const [error, setError] = useState('');

  const current = normalizeStage(stage);
  const style = STAGE_STYLES[current];
  const targets = TRANSITIONS[current];

  async function handleTransition(newStage: LifecycleStage) {
    if (!onTransition || newStage === current) return;
    setLoading(newStage);
    setError('');
    try {
      await onTransition(newStage);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to transition');
    } finally {
      setLoading('');
    }
  }

  return (
    <div style={{ marginBottom: '1rem' }}>
      <p className="section-label" style={{ marginBottom: '0.5rem' }}>
        Lifecycle — <span className="mono">{versionLabel}</span>
      </p>
      <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
        <span
          className="badge"
          style={{ background: style.bg, color: style.color, fontWeight: 700, padding: '0.3rem 0.75rem', fontSize: '0.8125rem' }}
          aria-label={`Current stage: ${current}`}
        >
          {current.charAt(0).toUpperCase() + current.slice(1)}
        </span>

        {!readOnly && targets.map((s) => (
          <button
            key={s}
            className="btn btn-ghost"
            style={{ fontSize: '0.75rem', padding: '0.25rem 0.625rem' }}
            onClick={() => handleTransition(s)}
            disabled={!!loading}
            aria-label={`Promote to ${s}`}
          >
            {loading === s ? 'Saving…' : `→ ${s.charAt(0).toUpperCase() + s.slice(1)}`}
          </button>
        ))}
      </div>
      {error && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginTop: '0.25rem' }}>{error}</p>}
    </div>
  );
}
