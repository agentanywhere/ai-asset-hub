'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Model } from '@/lib/api';
import { Pagination } from '@/components/asset/Pagination';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';

/** ISO alpha-2 → "🇮🇳 IN" */
function flagLabel(cc: string): string {
  if (cc.length !== 2) return cc;
  const A = 0x1f1e6;
  const flag = String.fromCodePoint(
    A + (cc.toUpperCase().charCodeAt(0) - 65),
    A + (cc.toUpperCase().charCodeAt(1) - 65),
  );
  return `${flag} ${cc.toUpperCase()}`;
}

const PAGE_SIZE = 20;

export function ModelsListClient() {
  const [models, setModels] = useState<Model[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [q, setQ] = useState('');
  const [tag, setTag] = useState('');
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const loadSeq = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeq.current;
    setLoading(true);
    setError('');
    try {
      const page = await api.getModelsPage(skip, PAGE_SIZE, {
        q: q || undefined,
        tag: tag || undefined,
        include_archived: includeArchived || undefined,
      });
      if (seq !== loadSeq.current) return;
      setModels(page.items);
      setTotal(page.total);
    } catch (err) {
      if (seq !== loadSeq.current) return;
      setError(err instanceof Error ? err.message : 'Failed to load models');
    } finally {
      if (seq === loadSeq.current) setLoading(false);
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
          placeholder="Search models…"
          style={{ width: 220 }}
          value={q}
          onChange={(e) => handleSearch(e.target.value)}
          aria-label="Search models"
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
              <th>Status</th>
              <th>Approval</th>
              <th>Jurisdiction</th>
              <th>Owner</th>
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
            ) : models.length === 0 ? (
              <tr>
                <td colSpan={6}>
                  <div className="empty-state">
                    <p className="empty-state-title">No models found</p>
                    <p>{q || tag ? 'Try adjusting your filters.' : 'Register a model or load demo data from the Dashboard.'}</p>
                  </div>
                </td>
              </tr>
            ) : (
              models.map((m) => {
                const statusVal = String((m.model_card as Record<string, unknown> | null)?.status ?? '').toUpperCase();
                const statusStyle =
                  statusVal === 'LIVE'
                    ? { background: 'var(--status-live-bg)', color: 'var(--status-live-fg)' }
                    : statusVal === 'IN_DEV' || statusVal === 'IN-DEV'
                      ? { background: 'var(--status-in-dev-bg)', color: 'var(--status-in-dev-fg)' }
                      : null;
                return (
                  <tr key={m.id}>
                    <td>
                      <Link href={`/models/${m.id}`} className="cell-link" data-testid="asset-row-link">
                        {m.name}
                      </Link>
                      {m.is_public ? (
                        <span
                          className="badge"
                          style={{
                            marginLeft: 'var(--space-2)',
                            background: 'var(--status-global-bg)',
                            color: 'var(--status-global-fg)',
                            fontSize: '0.7rem',
                          }}
                        >
                          Global
                        </span>
                      ) : null}
                    </td>
                    <td>
                      {statusStyle ? (
                        <span className="badge" style={{ ...statusStyle, fontWeight: 600 }}>
                          {statusVal === 'IN_DEV' ? 'IN DEV' : statusVal}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td><ApprovalStatusChip status={m.approval_status} /></td>
                    <td>{m.jurisdiction ? flagLabel(m.jurisdiction) : '—'}</td>
                    <td className="cell-muted">{m.owner ?? '—'}</td>
                    <td>
                      {(m.tags?.length ?? 0) > 0
                        ? (m.tags ?? []).slice(0, 3).map((t) => (
                            <span key={t} className="badge" style={{ marginRight: 'var(--space-1)' }}>{t}</span>
                          ))
                        : '—'}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <Pagination skip={skip} limit={PAGE_SIZE} total={total} onPage={setSkip} />
    </>
  );
}
