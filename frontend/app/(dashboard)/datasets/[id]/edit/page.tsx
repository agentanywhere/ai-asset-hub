'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Dataset } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';

export default function EditDatasetPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getDataset(id)
      .then((d) => {
        setDataset(d);
        setFields({ name: d.name, description: d.description ?? '', owner: d.owner ?? '', tags: d.tags ?? [] });
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load dataset'))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaveError('');
    setSaving(true);
    try {
      await api.patchDataset(id, {
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        tags: fields.tags,
      });
      router.push(`/datasets/${id}`);
      router.refresh();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to save');
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-muted" style={{ padding: '2rem' }}>Loading…</p>;
  if (loadError) return <p style={{ color: 'var(--danger)', padding: '2rem' }}>{loadError}</p>;
  if (!dataset) return <p className="text-muted" style={{ padding: '2rem' }}>Dataset not found.</p>;

  return (
    <>
      <header className="page-header">
        <Link href={`/datasets/${id}`} className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← {dataset.name}
        </Link>
        <h1 className="page-title">Edit dataset</h1>
        <p className="page-subtitle">Update metadata for {dataset.name}.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 520 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields
            values={fields}
            onChange={(updates) => setFields((v) => ({ ...v, ...updates }))}
            disabled={saving}
          />

          {saveError && (
            <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>
              {saveError}
            </p>
          )}

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? 'Saving…' : 'Save changes'}
            </button>
            <Link href={`/datasets/${id}`} className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
