'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Artifact } from '@/lib/api';
import { Pagination } from '@/components/asset/Pagination';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';

const PAGE_SIZE = 20;

function formatSize(bytes: number | null | undefined): string {
  if (bytes == null) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

export function ArtifactsListClient() {
  const [items, setItems] = useState<Artifact[]>([]);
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
      const page = await api.getArtifactsPage(skip, PAGE_SIZE, {
        q: q || undefined,
        tag: tag || undefined,
        include_archived: includeArchived || undefined,
      });
      setItems(page.items);
      setTotal(page.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load artifacts');
    } finally {
      setLoading(false);
    }
  }, [skip, q, tag, includeArchived]);

  useEffect(() => { load(); }, [load]);

  function handleSearch(newQ: string) {
    setQ(newQ);
    setSkip(0);
  }

  return (
    <>
      <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <input
          type="search"
          className="input"
          placeholder="Search artifacts…"
          style={{ width: 220 }}
          value={q}
          onChange={(e) => handleSearch(e.target.value)}
          aria-label="Search artifacts"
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
          <input
            type="checkbox"
            checked={includeArchived}
            onChange={(e) => { setIncludeArchived(e.target.checked); setSkip(0); }}
            aria-label="Include archived"
          />
          Include archived
        </label>
      </div>

      {error && <p style={{ color: 'var(--danger)', marginBottom: '1rem', fontSize: '0.875rem' }}>{error}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Type</th>
              <th>Owner</th>
              <th>File</th>
              <th>Approval</th>
              <th>Tags</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={6} style={{ padding: '1.5rem', textAlign: 'center', color: 'var(--text-muted)' }}>
                  Loading…
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={6}>
                  <div className="empty-state">
                    <p className="empty-state-title">No artifacts found</p>
                    <p>{q || tag ? 'Try adjusting your filters.' : 'Register an artifact or load demo data from the Dashboard.'}</p>
                  </div>
                </td>
              </tr>
            ) : (
              items.map((a) => (
                <tr key={a.id}>
                  <td>
                    <Link href={`/artifacts/${a.id}`} className="cell-link" data-testid="asset-row-link">
                      {a.name}
                    </Link>
                  </td>
                  <td className="cell-muted">{a.type_ ?? '—'}</td>
                  <td className="cell-muted">{a.owner ?? '—'}</td>
                  <td>
                    {a.storage_path ? (
                      <span className="badge badge-accent">{formatSize(a.file_size)}</span>
                    ) : (
                      <span className="cell-muted">No file</span>
                    )}
                  </td>
                  <td><ApprovalStatusChip status={a.approval_status} /></td>
                  <td>
                    {(a.tags?.length ?? 0) > 0
                      ? (a.tags ?? []).slice(0, 3).map((t) => (
                          <span key={t} className="badge" style={{ marginRight: '0.25rem' }}>{t}</span>
                        ))
                      : '—'}
                  </td>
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
