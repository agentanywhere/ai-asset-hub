'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Dataset } from '@/lib/api';
import { Pagination } from '@/components/asset/Pagination';

const PAGE_SIZE = 20;

export function DatasetsListClient() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [q, setQ] = useState('');
  const [tag, setTag] = useState('');
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const page = await api.getDatasetsPage(skip, PAGE_SIZE, {
        q: q || undefined,
        tag: tag || undefined,
        include_archived: includeArchived || undefined,
      });
      setDatasets(page.items);
      setTotal(page.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load datasets');
    } finally {
      setLoading(false);
    }
  }, [skip, q, tag, includeArchived]);

  useEffect(() => { load(); }, [load]);

  return (
    <>
      <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <input
          type="search"
          className="input"
          placeholder="Search datasets…"
          style={{ width: 220 }}
          value={q}
          onChange={(e) => { setQ(e.target.value); setSkip(0); }}
          aria-label="Search datasets"
        />
        <input
          type="search"
          className="input"
          placeholder="Filter by tag…"
          style={{ width: 160 }}
          value={tag}
          onChange={(e) => { setTag(e.target.value); setSkip(0); }}
          aria-label="Filter by tag"
        />
        <label style={{ display: 'flex', alignItems: 'center', gap: '0.375rem', fontSize: '0.875rem', color: 'var(--text-secondary)', cursor: 'pointer', userSelect: 'none' }}>
          <input type="checkbox" checked={includeArchived} onChange={(e) => { setIncludeArchived(e.target.checked); setSkip(0); }} aria-label="Include archived" />
          Include archived
        </label>
      </div>

      {error && <p style={{ color: 'var(--danger)', marginBottom: '1rem', fontSize: '0.875rem' }}>{error}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Owner</th>
              <th>Versions</th>
              <th>Tags</th>
              <th>Description</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={5} style={{ padding: '1.5rem', textAlign: 'center', color: 'var(--text-muted)' }}>Loading…</td></tr>
            ) : datasets.length === 0 ? (
              <tr>
                <td colSpan={5}>
                  <div className="empty-state">
                    <p className="empty-state-title">No datasets found</p>
                    <p>{q || tag ? 'Try adjusting your filters.' : 'Register a dataset or load demo data from the Dashboard.'}</p>
                  </div>
                </td>
              </tr>
            ) : (
              datasets.map((d) => (
                <tr key={d.id}>
                  <td><Link href={`/datasets/${d.id}`} className="cell-link" data-testid="asset-row-link">{d.name}</Link></td>
                  <td className="cell-muted">{d.owner ?? '—'}</td>
                  <td><span className="badge badge-accent">{d.versions?.length ?? 0} versions</span></td>
                  <td>{(d.tags?.length ?? 0) > 0 ? (d.tags ?? []).map((t) => <span key={t} className="badge" style={{ marginRight: '0.25rem' }}>{t}</span>) : '—'}</td>
                  <td className="cell-muted" style={{ maxWidth: 280 }}>{d.description ?? '—'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <Pagination skip={skip} limit={PAGE_SIZE} total={total} onPage={setSkip} />
    </>
  );
}
