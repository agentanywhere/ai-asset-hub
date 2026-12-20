'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { api, type AuditEventRead, type AuditExportFilters } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { AuditCefDownloadButton } from '@/components/AuditCefDownloadButton';
import { AuditPdfDownloadButton } from '@/components/AuditPdfDownloadButton';

export function AuditLogPageClient() {
  const [events, setEvents] = useState<AuditEventRead[] | null>(null);
  const [denied, setDenied] = useState(false);
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState('');
  const [resourceType, setResourceType] = useState('');
  const [actorUserId, setActorUserId] = useState('');
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const [limit, setLimit] = useState(300);
  const [pruneDays, setPruneDays] = useState(365);
  const [pruneMax, setPruneMax] = useState(50000);
  const [pruneBusy, setPruneBusy] = useState(false);
  const [pruneMsg, setPruneMsg] = useState<string | null>(null);

  const queryFilters: AuditExportFilters = useMemo(
    () => ({
      action: action.trim() || undefined,
      resource_type: resourceType.trim() || undefined,
      actor_user_id: actorUserId.trim() || undefined,
      since: since.trim() || undefined,
      until: until.trim() || undefined,
      limit,
    }),
    [action, resourceType, actorUserId, since, until, limit]
  );

  const load = useCallback(async () => {
    setLoading(true);
    setPruneMsg(null);
    try {
      const rows = await api.getAuditEvents(queryFilters);
      setEvents(rows);
      setDenied(false);
    } catch {
      setEvents(null);
      setDenied(true);
    } finally {
      setLoading(false);
    }
  }, [queryFilters]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runPrune() {
    setPruneBusy(true);
    setPruneMsg(null);
    try {
      const r = await api.postAuditPrune({ retention_days: pruneDays, max_deleted: pruneMax });
      setPruneMsg(`Deleted ${r.deleted} event(s) older than ${r.retention_days} days.`);
      await load();
    } catch (e) {
      setPruneMsg(e instanceof Error ? e.message : 'Prune failed');
    } finally {
      setPruneBusy(false);
    }
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Audit log' }]} />
      <header className="page-header">
        <h1 className="page-title">Unified audit log</h1>
        <p className="page-subtitle">Security and governance events (logins, API keys, module actions, and more). Admin only.</p>
        <div style={{ marginTop: '0.75rem', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.75rem' }}>
          <Link href="/" className="breadcrumbs-link">
            ← Back to catalog
          </Link>
          <Link href="/admin/governance" className="breadcrumbs-link">
            Governance
          </Link>
          {!denied && (
            <span style={{ display: 'inline-flex', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap' }}>
              <AuditCefDownloadButton filters={{ ...queryFilters, limit: 5000 }} />
              <AuditPdfDownloadButton filters={queryFilters} />
            </span>
          )}
        </div>
      </header>

      {!denied && (
        <div className="card content-card" style={{ marginBottom: '1rem' }}>
          <p className="section-label" style={{ marginTop: 0 }}>
            Filters
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '0.75rem' }}>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Action
              </span>
              <input className="input" value={action} onChange={(e) => setAction(e.target.value)} placeholder="e.g. login" />
            </label>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Resource type
              </span>
              <input className="input" value={resourceType} onChange={(e) => setResourceType(e.target.value)} placeholder="e.g. model" />
            </label>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Actor user id
              </span>
              <input className="input" value={actorUserId} onChange={(e) => setActorUserId(e.target.value)} placeholder="UUID" />
            </label>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Since (ISO)
              </span>
              <input className="input" value={since} onChange={(e) => setSince(e.target.value)} placeholder="2026-01-01T00:00:00Z" />
            </label>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Until (ISO)
              </span>
              <input className="input" value={until} onChange={(e) => setUntil(e.target.value)} />
            </label>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Limit
              </span>
              <input
                className="input"
                type="number"
                min={1}
                max={1000}
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value) || 200)}
              />
            </label>
          </div>
          <div style={{ marginTop: '0.75rem' }}>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()}>
              Apply filters
            </button>
          </div>
        </div>
      )}

      {!denied && (
        <div className="card content-card" style={{ marginBottom: '1rem' }}>
          <p className="section-label" style={{ marginTop: 0 }}>
            Retention prune
          </p>
          <p className="cell-muted" style={{ fontSize: '0.85rem', marginTop: 0 }}>
            Hard-delete audit rows older than the retention window (same as <span className="mono">POST /audit/prune</span>). Irreversible.
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'flex-end' }}>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Retention days
              </span>
              <input
                className="input"
                type="number"
                min={1}
                max={3650}
                value={pruneDays}
                onChange={(e) => setPruneDays(Number(e.target.value) || 365)}
              />
            </label>
            <label>
              <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                Max deleted
              </span>
              <input
                className="input"
                type="number"
                min={1}
                max={500000}
                value={pruneMax}
                onChange={(e) => setPruneMax(Number(e.target.value) || 50000)}
              />
            </label>
            <button type="button" className="btn btn-primary btn-sm" disabled={pruneBusy} onClick={() => void runPrune()}>
              {pruneBusy ? 'Pruning…' : 'Prune old events'}
            </button>
          </div>
          {pruneMsg && <p className="cell-muted" style={{ fontSize: '0.85rem', marginTop: '0.5rem' }}>{pruneMsg}</p>}
        </div>
      )}

      {denied && (
        <div className="card content-card">
          <p className="content-card-body">You do not have access to the audit log, or the request failed. Admin role required.</p>
        </div>
      )}

      {!denied && loading && <p className="cell-muted">Loading…</p>}

      {!denied && !loading && events && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Action</th>
                <th>Resource</th>
                <th>Actor</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {events.length === 0 ? (
                <tr>
                  <td colSpan={5} className="cell-muted" style={{ padding: '1.5rem' }}>
                    No events match these filters.
                  </td>
                </tr>
              ) : (
                events.map((e) => (
                  <tr key={e.id}>
                    <td className="cell-muted" style={{ whiteSpace: 'nowrap' }}>
                      <DateTime value={e.created_at} />
                    </td>
                    <td>
                      <code className="mono" style={{ fontSize: '0.75rem' }}>
                        {e.action}
                      </code>
                    </td>
                    <td>
                      {e.resource_type}
                      {e.resource_id && (
                        <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                          {e.resource_id.slice(0, 8)}…
                        </span>
                      )}
                    </td>
                    <td className="cell-muted mono" style={{ fontSize: '0.75rem' }}>
                      {e.actor_user_id?.slice(0, 8) ?? '—'}…
                    </td>
                    <td className="cell-muted" style={{ maxWidth: 280, fontSize: '0.75rem' }}>
                      {e.details ? JSON.stringify(e.details) : '—'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
