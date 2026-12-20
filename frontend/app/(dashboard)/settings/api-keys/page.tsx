'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { api, type ApiKeyRead, type ApiKeyCreated } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { Badge } from '@/components/ui/badge';
import { SettingsNavTabs } from '@/components/SettingsNavTabs';

export default function ApiKeysPage() {
  const [keys, setKeys] = useState<ApiKeyRead[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [creating, setCreating] = useState(false);
  const [reveal, setReveal] = useState<ApiKeyCreated | null>(null);

  // Responses can arrive out of order, so a slower earlier fetch must not overwrite
  // the list a later one already applied.
  const loadSeq = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeq.current;
    setErr(null);
    try {
      const k = await api.getApiKeys();
      if (seq === loadSeq.current) setKeys(k);
    } catch (e) {
      if (seq !== loadSeq.current) return;
      setErr(e instanceof Error ? e.message : 'Failed to load keys');
      setKeys(null);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function createKey(e: React.FormEvent) {
    e.preventDefault();
    setCreating(true);
    setErr(null);
    try {
      const c = await api.createApiKey({ name: name.trim() || undefined });
      setReveal(c);
      setName('');
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to create key');
    } finally {
      setCreating(false);
    }
  }

  async function revoke(id: string) {
    if (!confirm('Revoke this key? It will stop working for CI and CLI immediately.')) return;
    try {
      await api.revokeApiKey(id);
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Revoke failed');
    }
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'API keys' }]} />
      <header className="page-header">
        <h1 className="page-title">API keys</h1>
        <p className="page-subtitle">
          Create keys for <code>ahub</code> CLI, CI, and direct API access. The secret is shown only once. Store it in
          a secret manager.
        </p>
        <p style={{ marginTop: '0.5rem' }}>
          <Link href="/" className="breadcrumbs-link">
            ← Back to catalog
          </Link>
        </p>
      </header>

      <SettingsNavTabs />

      {reveal && (
        <div className="help-callout" style={{ marginBottom: '1rem' }}>
          <p style={{ fontWeight: 600, marginBottom: '0.5rem' }}>Key created — copy now</p>
          <code className="help-code" style={{ wordBreak: 'break-all' }}>
            {reveal.key}
          </code>
          <p className="help-muted" style={{ marginTop: '0.5rem' }}>
            Prefix for your records: {reveal.key_prefix}
          </p>
          <button type="button" className="btn btn-ghost" style={{ marginTop: '0.75rem' }} onClick={() => setReveal(null)}>
            I have stored it
          </button>
        </div>
      )}

      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <h2 className="content-card-title">Create a key</h2>
        <p className="content-card-body" style={{ marginBottom: '1rem' }}>Admin only. Keys are tied to your user.</p>
        <form onSubmit={createKey} style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'flex-end' }}>
          <div style={{ flex: '1 1 200px' }}>
            <label className="label">Name (optional)</label>
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="CI production" />
          </div>
          <button type="submit" className="btn btn-primary" disabled={creating}>
            {creating ? 'Creating…' : 'Create key'}
          </button>
        </form>
        {err && <p style={{ color: 'var(--danger)', marginTop: '0.75rem', fontSize: '0.875rem' }}>{err}</p>}
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name / prefix</th>
              <th>Created</th>
              <th>Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {keys === null && (
              <tr>
                <td colSpan={4} className="cell-muted">Loading…</td>
              </tr>
            )}
            {keys && keys.length === 0 && (
              <tr>
                <td colSpan={4}>
                  <div className="empty-state">
                    <p className="empty-state-title">No keys yet</p>
                    <p>Create a key, then <code>export AHUB_API_KEY=…</code> for scripts.</p>
                  </div>
                </td>
              </tr>
            )}
            {keys &&
              keys.map((k) => (
                <tr key={k.id}>
                  <td>
                    <span className="cell-link">{k.name || 'Unnamed'}</span>
                    <br />
                    <code className="mono" style={{ fontSize: '0.75rem' }}>
                      {k.key_prefix}
                    </code>
                  </td>
                  <td className="cell-muted"><DateTime value={k.created_at} /></td>
                  <td>
                    {k.revoked ? (
                      <Badge data-testid="api-key-status" variant="secondary">revoked</Badge>
                    ) : (
                      <Badge data-testid="api-key-status" variant="accent">active</Badge>
                    )}
                  </td>
                  <td>
                    {!k.revoked && (
                      <button type="button" className="btn btn-ghost" onClick={() => void revoke(k.id)} style={{ fontSize: '0.8125rem' }}>
                        Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
