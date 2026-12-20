import Link from 'next/link';
import { Activity } from 'lucide-react';
import { cookies } from 'next/headers';
import {
  api,
  type AnalyticsEventCount,
  type AnalyticsTopAsset,
  type OrgDashboard,
} from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { ObservabilityAlertChannels } from '@/components/ObservabilityAlertChannels';
import { hrefForSearchResult } from '@/lib/assetRoutes';

function getAuthCookie(cookieStore: Awaited<ReturnType<typeof cookies>>) {
  const t = cookieStore.get('auth_token')?.value;
  return t ? `auth_token=${t}` : undefined;
}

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

function EventMixBars({ events }: { events: AnalyticsEventCount[] }) {
  const total = events.reduce((s, e) => s + e.count, 0);
  if (events.length === 0 || total === 0) {
    return <p className="dashboard-panel-empty">No usage events recorded.</p>;
  }
  return (
    <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
      {events.map((e) => {
        const pct = Math.round((e.count / total) * 1000) / 10;
        return (
          <li key={e.event_type} style={{ marginBottom: '0.85rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8125rem', marginBottom: '0.25rem' }}>
              <span className="mono">{e.event_type}</span>
              <span className="cell-muted">
                {e.count.toLocaleString()} ({pct}%)
              </span>
            </div>
            <div
              style={{
                height: 8,
                borderRadius: 4,
                background: 'var(--border-subtle)',
                overflow: 'hidden',
              }}
            >
              <div
                style={{
                  width: `${pct}%`,
                  height: '100%',
                  borderRadius: 4,
                  background: 'linear-gradient(90deg, var(--primary), var(--primary-muted))',
                  minWidth: pct > 0 ? 4 : 0,
                }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function TopAssetTable({ rows, kind }: { rows: AnalyticsTopAsset[]; kind: string }) {
  if (rows.length === 0) {
    return <p className="dashboard-panel-empty">No {kind} events yet.</p>;
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Type</th>
            <th>Asset</th>
            <th style={{ textAlign: 'right' }}>Events</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => {
            const href = hrefForSearchResult({ asset_type: a.asset_type, id: a.asset_id });
            return (
              <tr key={`${a.asset_type}-${a.asset_id}-${kind}`}>
                <td className="cell-muted">{assetLabel(a.asset_type)}</td>
                <td>
                  {href ? (
                    <Link href={href} className="recent-list-link mono" style={{ fontSize: '0.8125rem' }}>
                      {a.asset_id.slice(0, 8)}…
                    </Link>
                  ) : (
                    <span className="mono" style={{ fontSize: '0.8125rem' }}>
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
  );
}

export default async function ObservabilityPage({
  searchParams,
}: {
  searchParams?: Promise<{ org?: string }>;
}) {
  const sp = searchParams ? await searchParams : {};
  const cookieStore = await cookies();
  const cookie = getAuthCookie(cookieStore);

  const me = await api.getMe(cookie).catch(() => null);
  if (!me || me.role !== 'admin') {
    return (
      <>
        <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Observability' }]} />
        <header className="page-header">
          <h1 className="page-title">Observability</h1>
          <p className="page-subtitle">Admin-only usage analytics.</p>
        </header>
        <div className="card content-card">
          <p className="content-card-body">You need an admin account to view catalog telemetry.</p>
          <Link href="/" className="btn btn-ghost" style={{ marginTop: '0.75rem' }}>
            Back to catalog
          </Link>
        </div>
      </>
    );
  }

  let edition: Awaited<ReturnType<typeof api.getEdition>> | null = null;
  let events: AnalyticsEventCount[] = [];
  let topViewed: AnalyticsTopAsset[] = [];
  let topDownloaded: AnalyticsTopAsset[] = [];
  let orgDashboard: OrgDashboard | null = null;
  let organizations: Awaited<ReturnType<typeof api.getOrganizations>> = [];
  let alertHints: { rules?: unknown[]; metrics_path?: string; notes?: string } | null = null;
  try {
    [edition, events, topViewed, topDownloaded, organizations] = await Promise.all([
      api.getEdition().catch(() => null),
      api.getAnalyticsEvents(undefined, cookie),
      api.getTopAssets({ event_type: 'view', limit: 50 }, cookie),
      api.getTopAssets({ event_type: 'download', limit: 50 }, cookie),
      api.getOrganizations(cookie).catch(() => []),
    ]);
  } catch {
    events = [];
    topViewed = [];
    topDownloaded = [];
    organizations = [];
  }

  if (edition?.edition === 'enterprise') {
    try {
      orgDashboard = await api.getOrgDashboard(
        sp.org ? { organization_id: sp.org } : {},
        cookie
      );
    } catch {
      orgDashboard = null;
    }
  }

  try {
    alertHints = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:9001'}/api/v1/observability/alert-hints`,
      {
        headers: cookie ? { Cookie: cookie } : {},
      }
    ).then((r) => (r.ok ? r.json() : null));
  } catch {
    alertHints = null;
  }

  const totalEvents = events.reduce((s, e) => s + e.count, 0);

  return (
    <>
      <Breadcrumbs
        items={[{ label: 'Dashboard', href: '/' }, { label: 'Observability' }]}
      />
      <header className="page-header">
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem' }}>
          <Activity size={28} strokeWidth={2} aria-hidden style={{ marginTop: '0.15rem', opacity: 0.9 }} />
          <div>
            <h1 className="page-title">Observability</h1>
            <p className="page-subtitle">
              Catalog usage telemetry — view/download counts by asset. Edition:{' '}
              <strong>{edition?.edition ?? 'unknown'}</strong>
              {edition?.edition === 'enterprise' && edition.tenant_isolation_mode
                ? ` · tenant isolation: ${edition.tenant_isolation_mode}`
                : null}
              .
            </p>
          </div>
        </div>
        <div style={{ marginTop: '1rem', display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
          <Link href="/discover" className="btn btn-ghost">
            Discover feeds
          </Link>
          <Link href="/admin/audit" className="btn btn-ghost">
            Audit log
          </Link>
          <Link href="/insights" className="btn btn-ghost">
            Org insights (UI)
          </Link>
        </div>
      </header>

      {edition?.edition === 'enterprise' && (
        <div className="dashboard-section">
          <div className="dashboard-section-head">
            <h2 className="dashboard-section-title">Org-scoped dashboard</h2>
            <p className="dashboard-section-desc">
              Admins with tenant bypass see platform-wide totals when no org is selected. Append{' '}
              <span className="mono">?org=&lt;organization_id&gt;</span> to this URL to filter.
            </p>
          </div>
          {organizations.length > 0 && (
            <p className="cell-muted" style={{ fontSize: '0.85rem', marginBottom: '0.75rem' }}>
              Quick links:
              {organizations.slice(0, 12).map((o) => (
                <Link
                  key={o.id}
                  href={`/admin/observability?org=${encodeURIComponent(o.id)}`}
                  className="recent-list-link mono"
                  style={{ marginLeft: '0.5rem', fontSize: '0.8rem' }}
                >
                  {o.slug}
                </Link>
              ))}
            </p>
          )}
          {orgDashboard ? (
            <div className="dashboard-panels" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))' }}>
              <div className="dashboard-panel dashboard-panel--analytics">
                <div className="dashboard-panel-header dashboard-panel-header--neutral">
                  <span>Runs (scoped)</span>
                </div>
                <div className="dashboard-panel-body">
                  <p style={{ margin: 0, fontSize: '0.9rem' }}>
                    Experiments: <strong>{orgDashboard.experiment_runs_count}</strong>
                  </p>
                  <p style={{ margin: '0.35rem 0 0', fontSize: '0.9rem' }}>
                    Evaluations: <strong>{orgDashboard.evaluation_runs_count}</strong>
                  </p>
                </div>
              </div>
              <div className="dashboard-panel dashboard-panel--analytics">
                <div className="dashboard-panel-header dashboard-panel-header--neutral">
                  <span>Retention buckets</span>
                </div>
                <div className="dashboard-panel-body">
                  <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                    {orgDashboard.usage_retention_buckets.map((b) => (
                      <li key={b.bucket} style={{ fontSize: '0.85rem' }}>
                        <span className="mono">{b.bucket}</span>
                        <span className="cell-muted"> — {b.count.toLocaleString()}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
              <div className="dashboard-panel dashboard-panel--analytics">
                <div className="dashboard-panel-header dashboard-panel-header--neutral">
                  <span>Org usage mix</span>
                </div>
                <div className="dashboard-panel-body">
                  {orgDashboard.usage_event_totals.length === 0 ? (
                    <p className="dashboard-panel-empty">No org-attributed events yet.</p>
                  ) : (
                    <EventMixBars events={orgDashboard.usage_event_totals} />
                  )}
                </div>
              </div>
              <div className="dashboard-panel dashboard-panel--analytics">
                <div className="dashboard-panel-header dashboard-panel-header--neutral">
                  <span>Storage</span>
                </div>
                <div className="dashboard-panel-body">
                  <p style={{ margin: 0, fontSize: '1rem' }}>
                    <strong>{formatBytes(orgDashboard.artifact_module_storage_bytes ?? 0)}</strong>
                  </p>
                  <p className="cell-muted" style={{ fontSize: '0.78rem', marginTop: '0.35rem' }}>
                    Artifacts + module packages
                  </p>
                </div>
              </div>
              <div className="dashboard-panel dashboard-panel--analytics">
                <div className="dashboard-panel-header dashboard-panel-header--neutral">
                  <span>Catalog events</span>
                </div>
                <div className="dashboard-panel-body">
                  <p style={{ margin: 0, fontSize: '0.85rem' }}>
                    24h: <strong>{(orgDashboard.catalog_usage_events_last_24h ?? 0).toLocaleString()}</strong>
                  </p>
                  <p style={{ margin: '0.25rem 0 0', fontSize: '0.85rem' }}>
                    7d: <strong>{(orgDashboard.catalog_usage_events_last_7d ?? 0).toLocaleString()}</strong>
                  </p>
                </div>
              </div>
              <div className="dashboard-panel dashboard-panel--analytics">
                <div className="dashboard-panel-header dashboard-panel-header--neutral">
                  <span>Top users</span>
                </div>
                <div className="dashboard-panel-body">
                  {(orgDashboard.top_users_by_catalog_events ?? []).length === 0 ? (
                    <p className="dashboard-panel-empty">No user-attributed events.</p>
                  ) : (
                    <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                      {(orgDashboard.top_users_by_catalog_events ?? []).slice(0, 8).map((u) => (
                        <li key={u.user_id} className="mono" style={{ fontSize: '0.78rem', marginBottom: '0.25rem' }}>
                          {u.user_id.slice(0, 8)}… <span className="cell-muted">{u.count}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          ) : (
            <p className="cell-muted">Could not load org dashboard (requires enterprise API).</p>
          )}
        </div>
      )}

      {edition?.edition === 'enterprise' && <ObservabilityAlertChannels />}

      {alertHints?.rules && (
        <div className="dashboard-section">
          <div className="dashboard-section-head">
            <h2 className="dashboard-section-title">Alert hints (Prometheus)</h2>
            <p className="dashboard-section-desc">
              {alertHints.notes ?? 'Suggested rules — tune labels and wire Alertmanager to Slack/PagerDuty.'} Scrape{' '}
              <span className="mono">{alertHints.metrics_path ?? '/metrics'}</span> when{' '}
              <span className="mono">PROMETHEUS_METRICS_ENABLED=true</span>.
            </p>
          </div>
          <pre
            className="card content-card"
            style={{
              fontSize: '0.75rem',
              overflow: 'auto',
              maxHeight: 280,
              margin: 0,
              padding: '1rem',
            }}
          >
            {JSON.stringify(alertHints.rules, null, 2)}
          </pre>
        </div>
      )}

      <div className="dashboard-section">
        <div className="dashboard-section-head">
          <h2 className="dashboard-section-title">Overview</h2>
          <p className="dashboard-section-desc">
            Aggregated from usage events · {totalEvents.toLocaleString()} total logged actions
          </p>
        </div>
        <div className="dashboard-panels">
          <div className="dashboard-panel dashboard-panel--analytics">
            <div className="dashboard-panel-header dashboard-panel-header--neutral">
              <span>Event mix</span>
            </div>
            <div className="dashboard-panel-body">
              <EventMixBars events={events} />
            </div>
          </div>
        </div>
      </div>

      <div className="dashboard-section">
        <div className="dashboard-section-head">
          <h2 className="dashboard-section-title">Top assets</h2>
          <p className="dashboard-section-desc">Ranked by raw event counts · deep links to detail pages</p>
        </div>
        <div className="dashboard-panels" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))' }}>
          <div className="dashboard-panel dashboard-panel--analytics">
            <div className="dashboard-panel-header dashboard-panel-header--neutral">
              <span>Top viewed (50)</span>
            </div>
            <div className="dashboard-panel-body">
              <TopAssetTable rows={topViewed} kind="view" />
            </div>
          </div>
          <div className="dashboard-panel dashboard-panel--analytics">
            <div className="dashboard-panel-header dashboard-panel-header--neutral">
              <span>Top downloaded (50)</span>
            </div>
            <div className="dashboard-panel-body">
              <TopAssetTable rows={topDownloaded} kind="download" />
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
