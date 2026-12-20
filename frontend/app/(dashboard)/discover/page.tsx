import Link from 'next/link';
import { cookies } from 'next/headers';
import { Compass } from 'lucide-react';
import { api } from '@/lib/api';
import type { SearchResultItem } from '@/lib/api';
import { DiscoveryAssist } from '@/components/DiscoveryAssist';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { hrefForSearchResult, labelForAssetType } from '@/lib/assetRoutes';

function getAuthCookie(cookieStore: Awaited<ReturnType<typeof cookies>>) {
  const t = cookieStore.get('auth_token')?.value;
  return t ? `auth_token=${t}` : undefined;
}

/**
 * Panel titles feed `data-testid="discovery-feed-${slug}"`. Renaming a title
 * changes the security regression locators in journey-tenant-isolation — update
 * that spec in the same commit if these strings must change.
 */
function column(title: string, subtitle: string | undefined, items: SearchResultItem[]) {
  const testId = `discovery-feed-${title.toLowerCase().replace(/\s+/g, '-')}`;
  return (
    <div className="dashboard-panel" data-testid={testId}>
      <div className="dashboard-panel-header dashboard-panel-header--indigo">
        <span>{title}</span>
      </div>
      <div className="dashboard-panel-body">
        {subtitle && <p className="discover-feed-lead">{subtitle}</p>}
        {items.length === 0 ? (
          <p className="discover-feed-empty">No data yet — browse registries or load demo data (admin).</p>
        ) : (
          <ul className="recent-list">
            {items.map((item) => {
              const href = hrefForSearchResult(item);
              return (
                <li key={`${item.asset_type}-${item.id}`}>
                  {href ? (
                    <Link href={href} className="recent-list-link" data-testid="asset-row-link">
                      {item.name}
                    </Link>
                  ) : (
                    <span>{item.name}</span>
                  )}
                  <span className="recent-list-meta">{labelForAssetType(item.asset_type)}</span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}

export default async function DiscoverPage() {
  const cookieStore = await cookies();
  const cookie = getAuthCookie(cookieStore);

  let trending: SearchResultItem[] = [];
  let recent: SearchResultItem[] = [];
  let featured: SearchResultItem[] = [];
  try {
    [trending, recent, featured] = await Promise.all([
      api.getDiscoveryTrending(20, cookie),
      api.getDiscoveryRecent(24, cookie),
      api.getDiscoveryFeatured(cookie),
    ]);
  } catch {
    /* handled below */
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Discover' }]} />
      <header className="page-header">
        <div className="page-header--with-icon">
          <span className="dashboard-section-icon discover-page-icon" aria-hidden>
            <Compass size={28} strokeWidth={2} />
          </span>
          <div>
            <h1 className="page-title">Discover</h1>
            <p className="page-subtitle">
              Trending usage, fresh registrations, curated highlights, and tag-based recommendations on every asset page.
            </p>
          </div>
        </div>
        <div className="page-header-actions">
          <Link href="/search" className="btn btn-primary">
            Global search
          </Link>
          <Link href="/" className="btn btn-ghost">
            Asset catalog
          </Link>
        </div>
      </header>

      <DiscoveryAssist />

      <div className="card content-card discover-explain">
        <p className="section-label">How recommendations work</p>
        <p className="discover-explain-body">
          Open any model, dataset, prompt, application, tool, or artifact — the <strong>Similar assets</strong> panel lists
          other catalog rows that share tags. More shared tags surface higher in the list. This complements keyword / semantic
          search when you are exploring related work.
        </p>
      </div>

      <div className="dashboard-section">
        <div className="dashboard-section-head">
          <h2 className="dashboard-section-title">Feeds</h2>
          <p className="dashboard-section-desc">Built from usage events and catalog timestamps · admin pins for featured</p>
        </div>
        <div className="dashboard-panels">
          {column('Trending', 'Most viewed assets recently (telemetry).', trending)}
          {column('Recently added', 'Newest rows across registries and modules.', recent)}
          {column('Featured', 'Pinned by admins for showcase.', featured)}
        </div>
      </div>
    </>
  );
}
