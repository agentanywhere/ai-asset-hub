'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { BarChart3 } from 'lucide-react';
import { api, type EditionInfo, type OrgDashboard } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { hrefForSearchResult } from '@/lib/assetRoutes';

function formatBytes(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v < 10 && i > 0 ? v.toFixed(1) : Math.round(v)} ${units[i]}`;
}

function assetLabel(assetType: string): string {
  switch (assetType) {
    case 'model':
      return 'Model';
    case 'dataset':
      return 'Dataset';
    case 'prompt':
      return 'Prompt';
    case 'artifact':
      return 'Artifact';
    case 'application':
      return 'Application';
    case 'tool':
      return 'Tool';
    case 'module':
      return 'Module';
    default:
      return assetType;
  }
}

export default function InsightsPage() {
  const [edition, setEdition] = useState<EditionInfo | null>(null);
  const [dash, setDash] = useState<OrgDashboard | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const ed = await api.getEdition();
        if (cancelled) return;
        setEdition(ed);
        if (ed.edition !== 'enterprise') {
          setLoading(false);
          return;
        }
        const d = await api.getOrgDashboard();
        if (!cancelled) setDash(d);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : 'Failed to load insights');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Insights' }]} />
      <header className="page-header">
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem' }}>
          <BarChart3 size={28} strokeWidth={2} aria-hidden style={{ marginTop: '0.15rem', opacity: 0.9 }} />
          <div>
            <h1 className="page-title">Organization insights</h1>
            <p className="page-subtitle">
              Per-tenant usage totals, retention buckets, and experiment/eval counts (Commercial edition).
            </p>
          </div>
        </div>
      </header>

      {loading && <p className="cell-muted">Loading…</p>}
      {error && (
        <div className="card content-card">
          <p>{error}</p>
          <Link href="/help" className="btn btn-ghost" style={{ marginTop: '0.75rem' }}>
            Help
          </Link>
        </div>
      )}
      {!loading && edition?.edition !== 'enterprise' && (
        <div className="card content-card">
          <p className="content-card-body">
            Organization dashboards require <strong>EDITION=enterprise</strong>. Community deployments still expose{' '}
            <Link href="/admin/observability">admin observability</Link> for global usage totals.
          </p>
        </div>
      )}
      {!loading && edition?.edition === 'enterprise' && dash && (
        <div className="dashboard-section">
          <div className="dashboard-section-head">
            <h2 className="dashboard-section-title">Usage overview</h2>
            <p className="dashboard-section-desc">
              Scoped to your organization
              {dash.organization_id ? (
                <>
                  {' '}
                  (<span className="mono">{dash.organization_id.slice(0, 8)}…</span>)
                </>
              ) : (
                ' (platform-wide — admin bypass)'
              )}
              .
            </p>
          </div>
          <div className="dashboard-panels" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))' }}>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Runs</span>
              </div>
              <div className="dashboard-panel-body">
                <p style={{ margin: 0, fontSize: '0.9rem' }}>
                  Experiment runs: <strong>{dash.experiment_runs_count}</strong>
                </p>
                <p style={{ margin: '0.5rem 0 0', fontSize: '0.9rem' }}>
                  Evaluation runs: <strong>{dash.evaluation_runs_count}</strong>
                </p>
                <p style={{ margin: '0.75rem 0 0', fontSize: '0.8rem' }} className="cell-muted">
                  <Link href="/experiments" className="recent-list-link">
                    Experiments
                  </Link>
                  {' · '}
                  <Link href="/evaluations" className="recent-list-link">
                    Evaluations
                  </Link>
                </p>
              </div>
            </div>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Event mix</span>
              </div>
              <div className="dashboard-panel-body">
                {dash.usage_event_totals.length === 0 ? (
                  <p className="dashboard-panel-empty">No usage events with org attribution yet.</p>
                ) : (
                  <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                    {dash.usage_event_totals.map((e) => (
                      <li key={e.event_type} className="mono" style={{ fontSize: '0.85rem', marginBottom: '0.35rem' }}>
                        {e.event_type}: {e.count.toLocaleString()}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Retention (catalog views/downloads)</span>
              </div>
              <div className="dashboard-panel-body">
                <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                  {dash.usage_retention_buckets.map((b) => (
                    <li key={b.bucket} style={{ fontSize: '0.85rem', marginBottom: '0.35rem' }}>
                      <span className="mono">{b.bucket}</span>
                      <span className="cell-muted"> — {b.count.toLocaleString()} events</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          <div className="dashboard-panels" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', marginTop: '1rem' }}>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Storage (artifacts + modules)</span>
              </div>
              <div className="dashboard-panel-body">
                <p style={{ margin: 0, fontSize: '1.1rem' }}>
                  <strong>{formatBytes(dash.artifact_module_storage_bytes ?? 0)}</strong>
                </p>
                <p className="cell-muted" style={{ fontSize: '0.8rem', marginTop: '0.5rem' }}>
                  Sum of artifact file sizes and module package bytes for this scope.
                </p>
              </div>
            </div>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Catalog activity (usage events)</span>
              </div>
              <div className="dashboard-panel-body">
                <p style={{ margin: 0, fontSize: '0.9rem' }}>
                  Last 24h: <strong>{(dash.catalog_usage_events_last_24h ?? 0).toLocaleString()}</strong>
                </p>
                <p style={{ margin: '0.35rem 0 0', fontSize: '0.9rem' }}>
                  Last 7d: <strong>{(dash.catalog_usage_events_last_7d ?? 0).toLocaleString()}</strong>
                </p>
                <p className="cell-muted" style={{ fontSize: '0.78rem', marginTop: '0.5rem' }}>
                  View/download events attributed to users (proxy for catalog engagement rate).
                </p>
              </div>
            </div>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Top users (by catalog events)</span>
              </div>
              <div className="dashboard-panel-body">
                {(dash.top_users_by_catalog_events ?? []).length === 0 ? (
                  <p className="dashboard-panel-empty">No user-attributed events yet.</p>
                ) : (
                  <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                    {(dash.top_users_by_catalog_events ?? []).map((u) => (
                      <li key={u.user_id} className="mono" style={{ fontSize: '0.82rem', marginBottom: '0.35rem' }}>
                        {u.user_id.slice(0, 8)}… <span className="cell-muted">— {u.count.toLocaleString()}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>

          <div className="dashboard-section-head" style={{ marginTop: '1.5rem' }}>
            <h2 className="dashboard-section-title">Top assets</h2>
            <p className="dashboard-section-desc">Views and downloads in your organization</p>
          </div>
          <div className="dashboard-panels" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))' }}>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Top viewed</span>
              </div>
              <div className="dashboard-panel-body">
                {dash.top_assets_view.length === 0 ? (
                  <p className="dashboard-panel-empty">No view events.</p>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <tbody>
                        {dash.top_assets_view.map((a) => {
                          const href = hrefForSearchResult({ asset_type: a.asset_type, id: a.asset_id });
                          return (
                            <tr key={`v-${a.asset_type}-${a.asset_id}`}>
                              <td className="cell-muted">{assetLabel(a.asset_type)}</td>
                              <td>
                                {href ? (
                                  <Link href={href} className="recent-list-link mono" style={{ fontSize: '0.8rem' }}>
                                    {a.asset_id.slice(0, 8)}…
                                  </Link>
                                ) : (
                                  <span className="mono" style={{ fontSize: '0.8rem' }}>
                                    {a.asset_id.slice(0, 8)}…
                                  </span>
                                )}
                              </td>
                              <td style={{ textAlign: 'right' }} className="cell-muted">
                                {a.count.toLocaleString()}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Top downloaded</span>
              </div>
              <div className="dashboard-panel-body">
                {dash.top_assets_download.length === 0 ? (
                  <p className="dashboard-panel-empty">No download events.</p>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <tbody>
                        {dash.top_assets_download.map((a) => {
                          const href = hrefForSearchResult({ asset_type: a.asset_type, id: a.asset_id });
                          return (
                            <tr key={`d-${a.asset_type}-${a.asset_id}`}>
                              <td className="cell-muted">{assetLabel(a.asset_type)}</td>
                              <td>
                                {href ? (
                                  <Link href={href} className="recent-list-link mono" style={{ fontSize: '0.8rem' }}>
                                    {a.asset_id.slice(0, 8)}…
                                  </Link>
                                ) : (
                                  <span className="mono" style={{ fontSize: '0.8rem' }}>
                                    {a.asset_id.slice(0, 8)}…
                                  </span>
                                )}
                              </td>
                              <td style={{ textAlign: 'right' }} className="cell-muted">
                                {a.count.toLocaleString()}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
