import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import type { SearchResultItem } from '@/lib/api';
import { hrefForSearchResult, labelForAssetType } from '@/lib/assetRoutes';

function getAuthCookie(cookieStore: Awaited<ReturnType<typeof cookies>>) {
  const t = cookieStore.get('auth_token')?.value;
  return t ? `auth_token=${t}` : undefined;
}

export async function DiscoveryInsights() {
  const cookieStore = await cookies();
  const cookie = getAuthCookie(cookieStore);
  let trending: SearchResultItem[] = [];
  let recent: SearchResultItem[] = [];
  let featured: SearchResultItem[] = [];
  try {
    [trending, recent, featured] = await Promise.all([
      api.getDiscoveryTrending(6, cookie),
      api.getDiscoveryRecent(6, cookie),
      api.getDiscoveryFeatured(cookie),
    ]);
  } catch {
    return null;
  }
  if (trending.length === 0 && recent.length === 0 && featured.length === 0) {
    return null;
  }

  const col = (title: string, items: SearchResultItem[]) => (
    <div className="dashboard-panel">
      <div className="dashboard-panel-header dashboard-panel-header--indigo">
        <span>{title}</span>
      </div>
      <div className="dashboard-panel-body">
        {items.length === 0 ? (
          <p className="cell-muted" style={{ padding: '0.5rem 0' }}>
            No data yet
          </p>
        ) : (
          <ul className="recent-list">
            {items.map((item) => {
              const href = hrefForSearchResult(item);
              return (
                <li key={`${item.asset_type}-${item.id}`}>
                  {href ? (
                    <Link href={href} className="recent-list-link">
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

  return (
    <div className="dashboard-section">
      <div className="dashboard-section-head">
        <h2 className="dashboard-section-title">Discovery</h2>
        <p className="dashboard-section-desc">
          Trending views, recently added, and curated featured pins ·{' '}
          <Link href="/discover" className="breadcrumbs-link">
            Open Discover
          </Link>
        </p>
      </div>
      <div className="dashboard-panels">
        {col('Trending', trending)}
        {col('Recently added', recent)}
        {col('Featured', featured)}
      </div>
    </div>
  );
}
