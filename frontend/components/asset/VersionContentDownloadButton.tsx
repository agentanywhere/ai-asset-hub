'use client';

import { useState } from 'react';
import { api, type CatalogAssetType } from '@/lib/api';

/** Triggers a browser download via the Hub streaming GET (not the MinIO-presigned URL). */
export function VersionContentDownloadButton({
  assetType,
  assetId,
  versionId,
}: {
  assetType: CatalogAssetType;
  assetId: string;
  versionId: string;
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleClick() {
    setLoading(true);
    setError('');
    try {
      const { url, filename } = await api.streamVersionContentDownload(assetType, assetId, versionId);
      const a = document.createElement('a');
      a.href = url;
      if (filename) a.download = filename;
      a.rel = 'noopener';
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Download failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ display: 'inline-flex', flexDirection: 'column', gap: '0.25rem' }}>
      <button
        type="button"
        className="btn btn-ghost"
        style={{ fontSize: '0.8125rem' }}
        onClick={() => void handleClick()}
        disabled={loading}
        data-testid="version-content-download"
      >
        {loading ? 'Preparing…' : 'Download file'}
      </button>
      {error && (
        <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.8125rem', margin: 0 }}>
          {error}
        </p>
      )}
    </div>
  );
}
