'use client';

import { useState } from 'react';
import { api } from '@/lib/api';
import { useRouter } from 'next/navigation';

/** Per-version upload. Prefer ContentBlockEditor on detail pages; kept for reuse. */
export function ArtifactUpload({
  artifactId,
  versionId,
}: {
  artifactId: string;
  versionId: string;
}) {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError('Select a file');
      return;
    }
    setError('');
    setLoading(true);
    try {
      await api.uploadVersionContent('artifacts', artifactId, versionId, file, true);
      router.refresh();
      setFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
      <input
        type="file"
        onChange={(e) => { setFile(e.target.files?.[0] ?? null); setError(''); }}
        disabled={loading}
        className="input"
        style={{ maxWidth: 280 }}
        aria-label="Select artifact file"
      />
      <button type="submit" className="btn btn-primary" disabled={loading || !file}>
        {loading ? 'Uploading…' : 'Upload'}
      </button>
      {error && <span style={{ fontSize: '0.875rem', color: 'var(--danger)' }}>{error}</span>}
    </form>
  );
}
