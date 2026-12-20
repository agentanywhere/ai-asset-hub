'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api, type SavedSearch } from '@/lib/api';

export function SavedSearches({
  currentParams,
}: {
  currentParams: { q?: string; asset_type?: string; owner?: string; tag?: string };
}) {
  const [list, setList] = useState<SavedSearch[]>([]);
  const [loading, setLoading] = useState(true);
  const [saveName, setSaveName] = useState('');
  const [saving, setSaving] = useState(false);
  const [showSave, setShowSave] = useState(false);

  useEffect(() => {
    api.getSavedSearches().then(setList).catch(() => setList([])).finally(() => setLoading(false));
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!saveName.trim()) return;
    setSaving(true);
    try {
      const params: Record<string, string> = {};
      if (currentParams.q) params.q = currentParams.q;
      if (currentParams.asset_type) params.asset_type = currentParams.asset_type;
      if (currentParams.owner) params.owner = currentParams.owner;
      if (currentParams.tag) params.tag = currentParams.tag;
      await api.createSavedSearch({ name: saveName.trim(), params });
      setSaveName('');
      setShowSave(false);
      const updated = await api.getSavedSearches();
      setList(updated);
    } finally {
      setSaving(false);
    }
  }

  function paramsToQuery(p: Record<string, string>): string {
    const u = new URLSearchParams(p);
    return u.toString();
  }

  async function handleDelete(id: string, e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    try {
      await api.deleteSavedSearch(id);
      setList((prev) => prev.filter((s) => s.id !== id));
    } catch {
      // ignore
    }
  }

  if (loading) return <p className="cell-muted" style={{ fontSize: '0.875rem' }}>Loading saved searches…</p>;

  return (
    <section
      className="card content-card"
      style={{ marginBottom: '1.5rem' }}
      data-testid="saved-searches"
      aria-labelledby="saved-searches-title"
    >
      <p id="saved-searches-title" className="section-label" style={{ marginTop: 0 }}>Saved searches</p>
      {list.length === 0 && !showSave ? (
        <p className="cell-muted" style={{ marginBottom: '0.75rem' }}>No saved searches yet. Save the current search to quick-access it later.</p>
      ) : (
        <ul style={{ listStyle: 'none', padding: 0, margin: '0 0 0.75rem 0' }}>
          {list.map((s) => (
            <li key={s.id} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.5rem' }}>
              <Link href={`/search?${paramsToQuery(s.params)}`} className="breadcrumbs-link" style={{ flex: 1 }}>
                {s.name}
              </Link>
              <button
                type="button"
                onClick={(e) => handleDelete(s.id, e)}
                className="btn btn-ghost"
                style={{ fontSize: '0.75rem', padding: '0.25rem 0.5rem' }}
                aria-label={`Delete ${s.name}`}
              >
                Delete
              </button>
            </li>
          ))}
        </ul>
      )}
      {showSave ? (
        <form onSubmit={handleSave} style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <input
            type="text"
            className="input"
            placeholder="Name for this search"
            value={saveName}
            onChange={(e) => setSaveName(e.target.value)}
            style={{ width: 220 }}
            autoFocus
          />
          <button type="submit" className="btn btn-primary" disabled={saving || !saveName.trim()}>
            {saving ? 'Saving…' : 'Save'}
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => { setShowSave(false); setSaveName(''); }}>
            Cancel
          </button>
        </form>
      ) : (
        <button type="button" className="btn btn-ghost" style={{ fontSize: '0.8125rem' }} onClick={() => setShowSave(true)}>
          Save current search
        </button>
      )}
    </section>
  );
}
