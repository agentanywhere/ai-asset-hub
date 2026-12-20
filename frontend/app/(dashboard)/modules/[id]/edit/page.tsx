'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { ModuleAsset } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';

export default function EditModulePage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [mod, setMod] = useState<ModuleAsset | null>(null);
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [orgScope, setOrgScope] = useState('');
  const [projectScope, setProjectScope] = useState('');
  const [visibility, setVisibility] = useState('private');
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getModule(id)
      .then((m) => {
        setMod(m);
        setFields({ name: m.name, description: m.description ?? '', owner: m.owner ?? '', tags: m.tags ?? [] });
        setOrgScope(m.org_scope ?? '');
        setProjectScope(m.project_scope ?? '');
        setVisibility(m.visibility ?? 'private');
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load'))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaveError('');
    setSaving(true);
    try {
      await api.patchModule(id, {
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        tags: fields.tags,
        org_scope: orgScope.trim() || undefined,
        project_scope: projectScope.trim() || undefined,
        visibility: visibility.trim() || undefined,
      });
      router.push(`/modules/${id}`);
      router.refresh();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to save');
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-muted" style={{ padding: '2rem' }}>Loading…</p>;
  if (loadError) return <p style={{ color: 'var(--danger)', padding: '2rem' }}>{loadError}</p>;
  if (!mod) return <p className="text-muted" style={{ padding: '2rem' }}>Module not found.</p>;

  return (
    <>
      <header className="page-header">
        <Link href={`/modules/${id}`} className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← {mod.name}
        </Link>
        <h1 className="page-title">Edit module</h1>
        <p className="page-subtitle">Update metadata for {mod.name}.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 520 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields values={fields} onChange={(u) => setFields((v) => ({ ...v, ...u }))} disabled={saving} />

          <label className="label" htmlFor="em-org">Org scope</label>
          <input id="em-org" className="input" value={orgScope} onChange={(e) => setOrgScope(e.target.value)} style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="em-project">Project scope</label>
          <input id="em-project" className="input" value={projectScope} onChange={(e) => setProjectScope(e.target.value)} style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="em-vis">Visibility</label>
          <select id="em-vis" className="input" value={visibility} onChange={(e) => setVisibility(e.target.value)} style={{ marginBottom: '1rem' }} disabled={saving}>
            <option value="private">private</option>
            <option value="org">org</option>
            <option value="project">project</option>
          </select>

          {saveError && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>{saveError}</p>}

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button>
            <Link href={`/modules/${id}`} className="btn btn-ghost">Cancel</Link>
          </div>
        </form>
      </div>
    </>
  );
}
