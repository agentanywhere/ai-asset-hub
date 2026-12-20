import Link from 'next/link';
import { cookies } from 'next/headers';
import {
  Cpu,
  MessageSquare,
  Database,
  Package,
  Wrench,
  FileArchive,
  ChevronRight,
  Boxes,
  Search,
  ArrowRight,
  BarChart3,
  Sparkles,
} from 'lucide-react';
import { api, type AnalyticsTopAsset, type AnalyticsEventCount } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { LoadDemoButton } from '@/components/LoadDemoButton';
import { HelpIcon } from '@/components/HelpIcon';
import { OnboardingWizard } from '@/components/OnboardingWizard';
import { DiscoveryInsights } from '@/components/DiscoveryInsights';

const statLinks = [
  { key: 'models', label: 'Models', href: '/models', icon: Cpu, accent: 'indigo' as const },
  { key: 'datasets', label: 'Datasets', href: '/datasets', icon: Database, accent: 'emerald' as const },
  { key: 'prompts', label: 'Prompts', href: '/prompts', icon: MessageSquare, accent: 'violet' as const },
  { key: 'applications', label: 'Applications', href: '/applications', icon: Package, accent: 'amber' as const },
  { key: 'tools', label: 'Tools', href: '/tools', icon: Wrench, accent: 'slate' as const },
  { key: 'artifacts', label: 'Artifacts', href: '/artifacts', icon: FileArchive, accent: 'rose' as const },
  { key: 'modules', label: 'Modules', href: '/modules', icon: Boxes, accent: 'indigo' as const },
];

function getAuthCookie(cookieStore: Awaited<ReturnType<typeof cookies>>) {
  const t = cookieStore.get('auth_token')?.value;
  return t ? `auth_token=${t}` : undefined;
}

async function getStats(cookie: string | undefined) {
  try {
    return await api.getStats(cookie);
  } catch {
    return { models: 0, prompts: 0, datasets: 0, applications: 0, tools: 0, artifacts: 0, modules: 0 };
  }
}

async function getRecent(cookie: string | undefined) {
  try {
    const [models, prompts, datasets, modules] = await Promise.all([
      api.getModels(0, 5, cookie),
      api.getPrompts(0, 5, cookie),
      api.getDatasets(0, 5, cookie),
      api.getModules({ limit: 5 }, cookie),
    ]);
    return { models, prompts, datasets, modules };
  } catch {
    return { models: [], prompts: [], datasets: [], modules: [] };
  }
}

function assetLink(assetType: string, assetId: string): string | null {
  switch (assetType) {
    case 'model':
      return `/models/${assetId}`;
    case 'dataset':
      return `/datasets/${assetId}`;
    case 'prompt':
      return `/prompts/${assetId}`;
    case 'artifact':
      return `/artifacts/${assetId}`;
    case 'application':
      return `/applications/${assetId}`;
    case 'tool':
      return `/tools/${assetId}`;
    case 'module':
      return `/modules/${assetId}`;
    default:
      return null;
  }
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

async function getAnalytics(cookie: string | undefined): Promise<{
  events: AnalyticsEventCount[];
  topViewed: AnalyticsTopAsset[];
  topDownloaded: AnalyticsTopAsset[];
  available: boolean;
}> {
  try {
    const [events, topViewed, topDownloaded] = await Promise.all([
      api.getAnalyticsEvents(undefined, cookie),
      api.getTopAssets({ event_type: 'view', limit: 5 }, cookie),
      api.getTopAssets({ event_type: 'download', limit: 5 }, cookie),
    ]);
    return { events, topViewed, topDownloaded, available: true };
  } catch {
    return { events: [], topViewed: [], topDownloaded: [], available: false };
  }
}

export default async function DashboardPage() {
  const cookieStore = await cookies();
  const cookie = getAuthCookie(cookieStore);
  const [stats, recent, analytics, me, editionInfo] = await Promise.all([
    getStats(cookie),
    getRecent(cookie),
    getAnalytics(cookie),
    api.getMe(cookie).catch(() => null),
    api.getEdition().catch(() => null),
  ]);
  const total =
    stats.models +
    stats.prompts +
    stats.datasets +
    stats.applications +
    stats.tools +
    stats.artifacts +
    stats.modules;
  const hasData = total > 0;

  return (
    <div className="dashboard-page">
      <Breadcrumbs items={[{ label: 'Asset catalog' }]} />

      <section className="dashboard-hero" aria-labelledby="dashboard-title">
        <div className="dashboard-hero-grid">
          <div className="dashboard-hero-copy">
            <span className="dashboard-hero-eyebrow">
              <Sparkles size={14} strokeWidth={2.2} aria-hidden />
              SOVEREIGN CATALOG
            </span>
            <div className="dashboard-hero-title-row">
              <h1 id="dashboard-title" className="dashboard-hero-title">
                Asset catalog
              </h1>
              <HelpIcon title="Dashboard help">
                Summary of all asset types. Click a KPI card to open that registry or search. Load demo data to seed
                sample assets (admin only). Use Search for global keyword or semantic search.
              </HelpIcon>
            </div>
            <p className="dashboard-hero-lead">
              Register, discover, and govern models, datasets, prompts, and files in one place—built for teams who ship AI
              responsibly.
            </p>
            <div className="dashboard-hero-actions">
              <Link href="/search" className="btn btn-primary btn-dashboard-primary">
                <Search size={18} strokeWidth={2.2} aria-hidden />
                Search assets
                <ArrowRight size={18} strokeWidth={2.2} aria-hidden />
              </Link>
              <Link href="/discover" className="btn btn-ghost btn-dashboard-secondary">
                Discover
              </Link>
              {me?.role === 'admin' && (
                <Link href="/modules/pending" className="btn btn-ghost btn-dashboard-secondary">
                  Pending approvals
                </Link>
              )}
              {!hasData && <LoadDemoButton variant="primary" className="btn-dashboard-secondary" />}
            </div>
          </div>

          <div className="dashboard-hero-metric" aria-label={`${total} total assets indexed`}>
            <span className="dashboard-hero-metric-value">{total}</span>
            <span className="dashboard-hero-metric-label">Assets indexed</span>
            <span className="dashboard-hero-metric-hint">Across registries &amp; modules</span>
          </div>
        </div>
      </section>

      <div className="dashboard-section">
        <div className="dashboard-section-head">
          <h2 className="dashboard-section-title">Registry overview</h2>
          <p className="dashboard-section-desc">Live counts · click through to manage</p>
        </div>
        <div className="dashboard-kpi-grid">
          {statLinks.map(({ key, label, href, icon: Icon, accent }) => (
            <Link key={key} href={href} className={`dashboard-kpi-link dashboard-kpi-link--${accent}`}>
              <div className="dashboard-kpi-card">
                <div className="dashboard-kpi-top">
                  <span className="dashboard-kpi-icon" aria-hidden>
                    <Icon size={22} strokeWidth={2} />
                  </span>
                  <ChevronRight className="dashboard-kpi-chevron" size={18} strokeWidth={2} aria-hidden />
                </div>
                <span className="dashboard-kpi-value">{(stats as Record<string, number>)[key] ?? 0}</span>
                <span className="dashboard-kpi-label">{label}</span>
              </div>
            </Link>
          ))}
        </div>
      </div>

      {hasData && me && <DiscoveryInsights />}

      {hasData && (
        <div className="dashboard-section">
          <div className="dashboard-section-head">
            <h2 className="dashboard-section-title">Recently updated</h2>
            <p className="dashboard-section-desc">Latest activity in core registries</p>
          </div>
          <div className="dashboard-panels">
            {recent.models.length > 0 && (
              <div className="dashboard-panel">
                <div className="dashboard-panel-header dashboard-panel-header--sky">
                  <Cpu size={18} strokeWidth={2} aria-hidden />
                  <span>Models</span>
                </div>
                <div className="dashboard-panel-body">
                  <ul className="recent-list">
                    {recent.models.map((m) => (
                      <li key={m.id}>
                        <Link href={`/models/${m.id}`} className="recent-list-link">
                          {m.name}
                        </Link>
                        <span className="recent-list-meta">{m.versions?.length ?? 0} ver</span>
                      </li>
                    ))}
                  </ul>
                  <Link href="/models" className="dashboard-panel-footer">
                    View all models
                    <ChevronRight size={16} strokeWidth={2} />
                  </Link>
                </div>
              </div>
            )}
            {recent.datasets.length > 0 && (
              <div className="dashboard-panel">
                <div className="dashboard-panel-header dashboard-panel-header--emerald">
                  <Database size={18} strokeWidth={2} aria-hidden />
                  <span>Datasets</span>
                </div>
                <div className="dashboard-panel-body">
                  <ul className="recent-list">
                    {recent.datasets.map((d) => (
                      <li key={d.id}>
                        <Link href={`/datasets/${d.id}`} className="recent-list-link">
                          {d.name}
                        </Link>
                        <span className="recent-list-meta">{d.versions?.length ?? 0} ver</span>
                      </li>
                    ))}
                  </ul>
                  <Link href="/datasets" className="dashboard-panel-footer">
                    View all datasets
                    <ChevronRight size={16} strokeWidth={2} />
                  </Link>
                </div>
              </div>
            )}
            {recent.prompts.length > 0 && (
              <div className="dashboard-panel">
                <div className="dashboard-panel-header dashboard-panel-header--violet">
                  <MessageSquare size={18} strokeWidth={2} aria-hidden />
                  <span>Prompts</span>
                </div>
                <div className="dashboard-panel-body">
                  <ul className="recent-list">
                    {recent.prompts.map((p) => (
                      <li key={p.id}>
                        <Link href={`/prompts/${p.id}`} className="recent-list-link">
                          {p.name}
                        </Link>
                        <span className="recent-list-meta">{p.versions?.length ?? 0} ver</span>
                      </li>
                    ))}
                  </ul>
                  <Link href="/prompts" className="dashboard-panel-footer">
                    View all prompts
                    <ChevronRight size={16} strokeWidth={2} />
                  </Link>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {analytics.available && (
        <div className="dashboard-section">
          <div className="dashboard-section-head">
            <h2 className="dashboard-section-title">
              <BarChart3 size={20} strokeWidth={2} className="dashboard-section-icon" aria-hidden />
              Usage insights
            </h2>
            <p className="dashboard-section-desc">Admin-only telemetry · views &amp; downloads</p>
          </div>
          <div className="dashboard-panels">
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Event counts</span>
              </div>
              <div className="dashboard-panel-body">
                {analytics.events.length === 0 ? (
                  <p className="dashboard-panel-empty">No usage events yet.</p>
                ) : (
                  <ul className="recent-list">
                    {analytics.events.map((e) => (
                      <li key={e.event_type}>
                        <span className="recent-list-link">{e.event_type}</span>
                        <span className="recent-list-meta">{e.count}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Top viewed</span>
              </div>
              <div className="dashboard-panel-body">
                {analytics.topViewed.length === 0 ? (
                  <p className="dashboard-panel-empty">No views recorded yet.</p>
                ) : (
                  <ul className="recent-list">
                    {analytics.topViewed.map((a) => {
                      const href = assetLink(a.asset_type, a.asset_id);
                      return (
                        <li key={`${a.asset_type}-${a.asset_id}-view`}>
                          {href ? (
                            <Link href={href} className="recent-list-link">
                              {assetLabel(a.asset_type)}: {a.asset_id.slice(0, 8)}
                            </Link>
                          ) : (
                            <span className="recent-list-link">
                              {assetLabel(a.asset_type)}: {a.asset_id.slice(0, 8)}
                            </span>
                          )}
                          <span className="recent-list-meta">{a.count}</span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </div>

            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Top downloads</span>
              </div>
              <div className="dashboard-panel-body">
                {analytics.topDownloaded.length === 0 ? (
                  <p className="dashboard-panel-empty">No downloads recorded yet.</p>
                ) : (
                  <ul className="recent-list">
                    {analytics.topDownloaded.map((a) => {
                      const href = assetLink(a.asset_type, a.asset_id);
                      return (
                        <li key={`${a.asset_type}-${a.asset_id}-download`}>
                          {href ? (
                            <Link href={href} className="recent-list-link">
                              {assetLabel(a.asset_type)}: {a.asset_id.slice(0, 8)}
                            </Link>
                          ) : (
                            <span className="recent-list-link">
                              {assetLabel(a.asset_type)}: {a.asset_id.slice(0, 8)}
                            </span>
                          )}
                          <span className="recent-list-meta">{a.count}</span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      <section className="dashboard-cta" aria-labelledby="dashboard-cta-title">
        <div className="dashboard-cta-inner">
          <div className="dashboard-cta-copy">
            <h2 id="dashboard-cta-title" className="dashboard-cta-title">
              {hasData ? 'Keep building your catalog' : 'Populate your hub'}
            </h2>
            <p className="dashboard-cta-desc">
              {hasData
                ? 'Search across types and owners, register new versions, and use tags so discovery stays fast as you scale.'
                : 'Load curated demo assets or register your own models, datasets, and prompts from the sidebar.'}
            </p>
          </div>
          <div className="dashboard-cta-actions">
            <Link href="/search" className="btn btn-primary btn-dashboard-primary">
              Global search
            </Link>
            <Link href="/models" className="btn btn-ghost dashboard-cta-ghost">
              Models
            </Link>
            <Link href="/datasets" className="btn btn-ghost dashboard-cta-ghost">
              Datasets
            </Link>
            <Link href="/prompts" className="btn btn-ghost dashboard-cta-ghost">
              Prompts
            </Link>
            {hasData && <LoadDemoButton variant="ghost" className="dashboard-cta-ghost" />}
          </div>
        </div>
      </section>

      <OnboardingWizard
        hasData={hasData}
        isAdmin={me?.role === 'admin'}
        isEnterprise={editionInfo?.edition === 'enterprise'}
      />
    </div>
  );
}
