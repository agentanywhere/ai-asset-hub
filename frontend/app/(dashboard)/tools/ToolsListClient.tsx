'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Tool } from '@/lib/api';
import { Pagination } from '@/components/asset/Pagination';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';

const PAGE_SIZE = 20;

export function ToolsListClient() {
  const [items, setItems] = useState<Tool[]>([]);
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
      const page = await api.getToolsPage(skip, PAGE_SIZE, {
        q: q || undefined,
        tag: tag || undefined,
        include_archived: includeArchived || undefined,
      });
      setItems(page.items);
      setTotal(page.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load tools');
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
          placeholder="Search tools…"
          style={{ width: 220 }}
          value={q}
          onChange={(e) => handleSearch(e.target.value)}
          aria-label="Search tools"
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
              <th>Status</th>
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
                    <p className="empty-state-title">No tools found</p>
                    <p>{q || tag ? 'Try adjusting your filters.' : 'Register a tool or load demo data from the Dashboard.'}</p>
                  </div>
                </td>
              </tr>
            ) : (
              items.map((t) => (
                <tr key={t.id}>
                  <td>
                    <Link href={`/tools/${t.id}`} className="cell-link" data-testid="asset-row-link">
                      {t.name}
                    </Link>
                  </td>
                  <td className="cell-muted">{t.type_ ?? '—'}</td>
                  <td className="cell-muted">{t.owner ?? '—'}</td>
                  <td className="cell-muted">{t.status ?? '—'}</td>
                  <td><ApprovalStatusChip status={t.approval_status} /></td>
                  <td>
                    {(t.tags?.length ?? 0) > 0
                      ? (t.tags ?? []).slice(0, 3).map((tagName) => (
                          <span key={tagName} className="badge" style={{ marginRight: '0.25rem' }}>{tagName}</span>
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
