'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Artifact } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';

export default function EditArtifactPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [artifact, setArtifact] = useState<Artifact | null>(null);
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [type_, setType_] = useState('');
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getArtifact(id)
      .then((a) => {
        setArtifact(a);
        setFields({ name: a.name, description: a.description ?? '', owner: a.owner ?? '', tags: a.tags ?? [] });
        setType_(a.type_ ?? '');
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load'))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaveError('');
    setSaving(true);
    try {
      await api.patchArtifact(id, {
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        tags: fields.tags,
        type_: type_.trim() || undefined,
      });
      router.push(`/artifacts/${id}`);
      router.refresh();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to save');
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-muted" style={{ padding: '2rem' }}>Loading…</p>;
  if (loadError) return <p style={{ color: 'var(--danger)', padding: '2rem' }}>{loadError}</p>;
  if (!artifact) return <p className="text-muted" style={{ padding: '2rem' }}>Artifact not found.</p>;

  return (
    <>
      <header className="page-header">
        <Link href={`/artifacts/${id}`} className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← {artifact.name}
        </Link>
        <h1 className="page-title">Edit artifact</h1>
        <p className="page-subtitle">Update metadata for {artifact.name}.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 520 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields values={fields} onChange={(u) => setFields((v) => ({ ...v, ...u }))} disabled={saving} />

          <label className="label" htmlFor="ea-type">Type</label>
          <input id="ea-type" className="input" value={type_} onChange={(e) => setType_(e.target.value)} placeholder="e.g. checkpoint / weights" style={{ marginBottom: '1rem' }} disabled={saving} />

          {saveError && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>{saveError}</p>}

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button>
            <Link href={`/artifacts/${id}`} className="btn btn-ghost">Cancel</Link>
          </div>
        </form>
      </div>
    </>
  );
}
