'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Tool } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';

export default function EditToolPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [tool, setTool] = useState<Tool | null>(null);
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [type_, setType_] = useState('');
  const [task, setTask] = useState('');
  const [framework, setFramework] = useState('');
  const [license, setLicense] = useState('');
  const [status, setStatus] = useState('');
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getTool(id)
      .then((t) => {
        setTool(t);
        setFields({ name: t.name, description: t.description ?? '', owner: t.owner ?? '', tags: t.tags ?? [] });
        setType_(t.type_ ?? '');
        setTask(t.task ?? '');
        setFramework(t.framework ?? '');
        setLicense(t.license ?? '');
        setStatus(t.status ?? '');
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load'))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaveError('');
    setSaving(true);
    try {
      await api.patchTool(id, {
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        tags: fields.tags,
        type: type_.trim() || undefined,
        task: task.trim() || undefined,
        framework: framework.trim() || undefined,
        license: license.trim() || undefined,
        status: status.trim() || undefined,
      });
      router.push(`/tools/${id}`);
      router.refresh();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to save');
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-muted" style={{ padding: '2rem' }}>Loading…</p>;
  if (loadError) return <p style={{ color: 'var(--danger)', padding: '2rem' }}>{loadError}</p>;
  if (!tool) return <p className="text-muted" style={{ padding: '2rem' }}>Tool not found.</p>;

  return (
    <>
      <header className="page-header">
        <Link href={`/tools/${id}`} className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← {tool.name}
        </Link>
        <h1 className="page-title">Edit tool</h1>
        <p className="page-subtitle">Update metadata for {tool.name}.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 540 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields values={fields} onChange={(u) => setFields((v) => ({ ...v, ...u }))} disabled={saving} />

          <label className="label" htmlFor="et-type">Type</label>
          <select
            id="et-type"
            className="input"
            value={type_}
            onChange={(e) => setType_(e.target.value)}
            aria-label="Type"
            style={{ marginBottom: '1rem' }}
            disabled={saving}
          >
            <option value="">—</option>
            <option value="rest">rest</option>
            <option value="mcp">mcp</option>
          </select>

          <label className="label" htmlFor="et-task">Task</label>
          <input id="et-task" className="input" value={task} onChange={(e) => setTask(e.target.value)} placeholder="e.g. retrieval" style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="et-framework">Framework</label>
          <input id="et-framework" className="input" value={framework} onChange={(e) => setFramework(e.target.value)} placeholder="e.g. langchain" style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="et-license">License</label>
          <input id="et-license" className="input" value={license} onChange={(e) => setLicense(e.target.value)} placeholder="e.g. internal" style={{ marginBottom: '1rem' }} disabled={saving} />

          <label className="label" htmlFor="et-status">Status</label>
          <input id="et-status" className="input" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="e.g. stable" style={{ marginBottom: '1rem' }} disabled={saving} />

          {saveError && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>{saveError}</p>}

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save changes'}</button>
            <Link href={`/tools/${id}`} className="btn btn-ghost">Cancel</Link>
          </div>
        </form>
      </div>
    </>
  );
}
