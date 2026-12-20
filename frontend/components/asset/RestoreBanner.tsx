'use client';

import { useState } from 'react';
import { api } from '@/lib/api';

type RestoreBannerProps = {
  assetType: string;
  assetId: string;
  assetName: string;
  onRestored?: () => void;
};

export function RestoreBanner({ assetType, assetId, assetName, onRestored }: RestoreBannerProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleRestore() {
    setLoading(true);
    setError('');
    try {
      await api.restoreAsset(assetType, assetId);
      onRestored?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to restore');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div
      role="alert"
      className="restore-banner"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '1rem',
        padding: '0.75rem 1rem',
        background: 'var(--restore-banner-bg)',
        border: '1px solid var(--restore-banner-border)',
        borderRadius: 'var(--radius)',
        marginBottom: '1.25rem',
        flexWrap: 'wrap',
      }}
    >
      <div>
        <span style={{ fontWeight: 600, fontSize: '0.875rem', color: 'var(--restore-banner-title)' }}>
          Archived
        </span>
        <span style={{ fontSize: '0.875rem', color: 'var(--restore-banner-body)', marginLeft: '0.5rem' }}>
          &quot;{assetName}&quot; is archived and not visible in the main catalogue.
        </span>
        {error && (
          <span style={{ fontSize: '0.8125rem', color: 'var(--danger)', display: 'block', marginTop: '0.25rem' }}>
            {error}
          </span>
        )}
      </div>
      <button
        className="btn btn-ghost"
        style={{ fontSize: '0.8125rem', borderColor: 'var(--restore-banner-border)', color: 'var(--restore-banner-title)' }}
        onClick={handleRestore}
        disabled={loading}
      >
        {loading ? 'Restoring…' : 'Restore to catalogue'}
      </button>
    </div>
  );
}
