'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Application } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';

export default function EditApplicationPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [app, setApp] = useState<Application | null>(null);
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [task, setTask] = useState('');
  const [framework, setFramework] = useState('');
  const [license, setLicense] = useState('');
  const [status, setStatus] = useState('');
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getApplication(id)
      .then((a) => {
        setApp(a);
        setFields({ name: a.name, description: a.description ?? '', owner: a.owner ?? '', tags: a.tags ?? [] });
        setTask(a.task ?? '');
        setFramework(a.framework ?? '');
        setLicense(a.license ?? '');
        setStatus(a.status ?? '');
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load'))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaveError('');
    setSaving(true);
    try {
      await api.patchApplication(id, {
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        tags: fields.tags,
        task: task.trim() || undefined,
        framework: framework.trim() || undefined,
        license: license.trim() || undefined,
        status: status.trim() || undefined,
      });
      router.push(`/applications/${id}`);
      router.refresh();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to save');
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-muted" style={{ padding: '2rem' }}>Loading…</p>;
  if (loadError) return <p style={{ color: 'var(--danger)', padding: '2rem' }}>{loadError}</p>;
  if (!app) return <p className="text-muted" style={{ padding: '2rem' }}>Application not found.</p>;

  return (
    <>
      <header className="page-header">
        <Link href={`/applications/${id}`} className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← {app.name}
        </Link>
        <h1 className="page-title">Edit application</h1>
        <p className="page-subtitle">Update metadata for {app.name}.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 540 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields values={fields} onChange={(u) => setFields((v) => ({ ...v, ...u }))} disabled={saving} />

          <label className="label" htmlFor="ea-task">Task</label>
          <input id="ea-task" className="input" value={task} onChange={(e) => setTask(e.target.value)} placeholder="e.g. classification" style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="ea-framework">Framework</label>
          <input id="ea-framework" className="input" value={framework} onChange={(e) => setFramework(e.target.value)} placeholder="e.g. pytorch" style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="ea-license">License</label>
          <input id="ea-license" className="input" value={license} onChange={(e) => setLicense(e.target.value)} placeholder="e.g. internal" style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="ea-status">Status</label>
          <input id="ea-status" className="input" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="e.g. production" style={{ marginBottom: '1rem' }} disabled={saving} />

          {saveError && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>{saveError}</p>}

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button>
            <Link href={`/applications/${id}`} className="btn btn-ghost">Cancel</Link>
          </div>
        </form>
      </div>
    </>
  );
}
