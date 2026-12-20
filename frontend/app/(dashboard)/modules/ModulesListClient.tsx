'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { ModuleAsset } from '@/lib/api';
import { Pagination } from '@/components/asset/Pagination';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';

const PAGE_SIZE = 20;

export function ModulesListClient() {
  const [modules, setModules] = useState<ModuleAsset[]>([]);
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
      const page = await api.getModulesPage(skip, PAGE_SIZE, {
        q: q || undefined,
        tag: tag || undefined,
        include_archived: includeArchived || undefined,
      });
      setModules(page.items);
      setTotal(page.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load modules');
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
          placeholder="Search modules…"
          style={{ width: 220 }}
          value={q}
          onChange={(e) => handleSearch(e.target.value)}
          aria-label="Search modules"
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
              <th>Org</th>
              <th>Project</th>
              <th>Owner</th>
              <th>Visibility</th>
              <th>Approval</th>
              <th>Tags</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} style={{ padding: '1.5rem', textAlign: 'center', color: 'var(--text-muted)' }}>
                  Loading…
                </td>
              </tr>
            ) : modules.length === 0 ? (
              <tr>
                <td colSpan={7}>
                  <div className="empty-state">
                    <p className="empty-state-title">No modules found</p>
                    <p>{q || tag ? 'Try adjusting your filters.' : 'Create a module, publish a version, upload package, then approve.'}</p>
                  </div>
                </td>
              </tr>
            ) : (
              modules.map((m) => (
                <tr key={m.id}>
                  <td>
                    <Link href={`/modules/${m.id}`} className="cell-link" data-testid="asset-row-link">{m.name}</Link>
                    {m.archived_at ? (
                      <span className="badge" style={{ marginLeft: '0.4rem', fontSize: '0.7rem' }}>Archived</span>
                    ) : null}
                  </td>
                  <td className="cell-muted">{m.org_scope ?? '—'}</td>
                  <td className="cell-muted">{m.project_scope ?? '—'}</td>
                  <td className="cell-muted">{m.owner ?? '—'}</td>
                  <td><span className="badge">{m.visibility}</span></td>
                  <td>
                    <ApprovalStatusChip
                      status={m.archived_at ? 'archived' : m.approval_status}
                    />
                  </td>
                  <td>
                    {(m.tags?.length ?? 0) > 0
                      ? (m.tags ?? []).slice(0, 3).map((t) => (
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
