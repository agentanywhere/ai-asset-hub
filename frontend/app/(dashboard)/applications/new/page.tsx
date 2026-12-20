'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function NewApplicationPage() {
  const router = useRouter();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [owner, setOwner] = useState('');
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
      const data = await api.createApplication({
        name: name.trim(),
        description: description.trim() || undefined,
        owner: owner.trim() || undefined,
        tags,
        task: task.trim() || undefined,
        framework: framework.trim() || undefined,
        license: license.trim() || undefined,
        status: status.trim() || undefined,
      });
      router.push(`/applications/${data.id}`);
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
        <Link href="/applications" className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← Applications
        </Link>
        <h1 className="page-title">Register application</h1>
        <p className="page-subtitle">Describe your AI service for discovery and governance.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 520 }}>
        <form onSubmit={handleSubmit}>
          <label className="label" htmlFor="na-name">Name *</label>
          <input id="na-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="na-desc">Description</label>
          <textarea id="na-desc" className="input" value={description} onChange={(e) => setDescription(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="na-owner">Owner</label>
          <input id="na-owner" className="input" value={owner} onChange={(e) => setOwner(e.target.value)} style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="na-task">Task</label>
          <input id="na-task" className="input" value={task} onChange={(e) => setTask(e.target.value)} placeholder="e.g. classification" style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="na-framework">Framework</label>
          <input id="na-framework" className="input" value={framework} onChange={(e) => setFramework(e.target.value)} placeholder="e.g. pytorch" style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="na-license">License</label>
          <input id="na-license" className="input" value={license} onChange={(e) => setLicense(e.target.value)} placeholder="e.g. internal" style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="na-status">Status</label>
          <input id="na-status" className="input" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="e.g. production" style={{ marginBottom: '1rem' }} />
          <label className="label" htmlFor="na-tags">Tags (comma-separated)</label>
          <input id="na-tags" className="input" value={tagsStr} onChange={(e) => setTagsStr(e.target.value)} style={{ marginBottom: '1rem' }} />
          {error && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem' }}>{error}</p>}
          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Saving…' : 'Register'}
            </button>
            <Link href="/applications" className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
