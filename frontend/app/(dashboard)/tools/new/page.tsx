'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function NewToolPage() {
  const router = useRouter();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [owner, setOwner] = useState('');
  const [type, setType] = useState('');
  const [tagsStr, setTagsStr] = useState('');
  const [task, setTask] = useState('');
  const [framework, setFramework] = useState('');
  const [license, setLicense] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const tags = tagsStr.trim() ? tagsStr.split(',').map((t) => t.trim()).filter(Boolean) : undefined;
      const data = await api.createTool({
        name: name.trim(),
        description: description.trim() || undefined,
        owner: owner.trim() || undefined,
        type: type.trim() || undefined,
        tags,
        task: task.trim() || undefined,
        framework: framework.trim() || undefined,
        license: license.trim() || undefined,
        status: status.trim() || undefined,
      });
      router.push(`/tools/${data.id}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register');
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <Link href="/tools" className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← Tools
        </Link>
        <h1 className="page-title">Register tool</h1>
        <p className="page-subtitle">Callable service or connector for discovery.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 520 }}>
        <form onSubmit={handleSubmit}>
          <label className="label" htmlFor="nt-name">Name *</label>
          <input id="nt-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="nt-desc">Description</label>
          <textarea id="nt-desc" className="input" value={description} onChange={(e) => setDescription(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="nt-owner">Owner</label>
          <input id="nt-owner" className="input" value={owner} onChange={(e) => setOwner(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="nt-type">Type</label>
          <select
            id="nt-type"
            className="input"
            value={type}
            onChange={(e) => setType(e.target.value)}
            aria-label="Type"
            style={{ marginBottom: '1rem' }}
          >
            <option value="">—</option>
            <option value="rest">rest</option>
            <option value="mcp">mcp</option>
          </select>
          <label className="label" htmlFor="nt-task">Task</label>
          <input id="nt-task" className="input" value={task} onChange={(e) => setTask(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="nt-framework">Framework</label>
          <input id="nt-framework" className="input" value={framework} onChange={(e) => setFramework(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="nt-license">License</label>
          <input id="nt-license" className="input" value={license} onChange={(e) => setLicense(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="nt-status">Status</label>
          <input id="nt-status" className="input" value={status} onChange={(e) => setStatus(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="nt-tags">Tags (comma-separated)</label>
          <input id="nt-tags" className="input" value={tagsStr} onChange={(e) => setTagsStr(e.target.value)} style={{ marginBottom: '1rem' }} />
          {error && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem' }}>{error}</p>}
          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Saving…' : 'Register'}
            </button>
            <Link href="/tools" className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
