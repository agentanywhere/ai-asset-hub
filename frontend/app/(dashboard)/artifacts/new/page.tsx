'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function NewArtifactPage() {
  const router = useRouter();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [owner, setOwner] = useState('');
  const [type, setType] = useState('');
  const [tagsStr, setTagsStr] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const tags = tagsStr.trim() ? tagsStr.split(',').map((t) => t.trim()).filter(Boolean) : undefined;
      const data = await api.createArtifact({
        name: name.trim(),
        description: description.trim() || undefined,
        owner: owner.trim() || undefined,
        type: type.trim() || undefined,
        tags,
      });
      router.push(`/artifacts/${data.id}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register artifact');
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <Link href="/artifacts" className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← Artifacts
        </Link>
        <h1 className="page-title">Register artifact</h1>
        <p className="page-subtitle">Add a new artifact. You can upload a file on the next page.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 480 }}>
        <form onSubmit={handleSubmit}>
          <label className="label" htmlFor="nart-name">Name *</label>
          <input
            id="nart-name"
            className="input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. my-model-weights-v1"
            required
            style={{ marginBottom: '1rem' }}
          />
          <label className="label" htmlFor="nart-desc">Description</label>
          <textarea
            id="nart-desc"
            className="input"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Optional description"
            style={{ marginBottom: '1rem' }}
          />
          <label className="label" htmlFor="nart-owner">Owner</label>
          <input
            id="nart-owner"
            className="input"
            value={owner}
            onChange={(e) => setOwner(e.target.value)}
            placeholder="e.g. ml-team"
            style={{ marginBottom: '1rem' }}
          />
          <label className="label" htmlFor="nart-type">Type</label>
          <input
            id="nart-type"
            className="input"
            value={type}
            onChange={(e) => setType(e.target.value)}
            placeholder="e.g. weights, embeddings, checkpoint"
            style={{ marginBottom: '1rem' }}
          />
          <label className="label" htmlFor="nart-tags">Tags (comma-separated)</label>
          <input
            id="nart-tags"
            className="input"
            value={tagsStr}
            onChange={(e) => setTagsStr(e.target.value)}
            placeholder="e.g. finance, model"
            style={{ marginBottom: '1rem' }}
          />
          {error && (
            <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>
              {error}
            </p>
          )}
          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Registering…' : 'Register artifact'}
            </button>
            <Link href="/artifacts" className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
