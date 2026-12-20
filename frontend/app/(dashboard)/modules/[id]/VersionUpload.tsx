'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';

export function VersionUpload({ moduleId, versionId }: { moduleId: string; versionId: string }) {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setError('');
    setLoading(true);
    try {
      await api.uploadModulePackage(moduleId, versionId, file);
      router.refresh();
      setFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={submit} style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
      <input
        type="file"
        className="input"
        onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        disabled={loading}
        style={{ maxWidth: 280 }}
      />
      <button type="submit" className="btn btn-primary" disabled={loading || !file}>
        {loading ? 'Uploading…' : 'Upload package'}
      </button>
      {error && <span style={{ color: 'var(--danger)', fontSize: '0.8125rem' }}>{error}</span>}
    </form>
  );
}

