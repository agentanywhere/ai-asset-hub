'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { api, type SearchResultItem } from '@/lib/api';
import { hrefForSearchResult, labelForAssetType } from '@/lib/assetRoutes';

type Props = {
  assetType: 'model' | 'dataset' | 'prompt' | 'application' | 'tool' | 'artifact' | 'module';
  assetId: string;
};

export function AssetRecommendationsPanel({ assetType, assetId }: Props) {
  const [items, setItems] = useState<SearchResultItem[] | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    let cancelled = false;
    void api
      .getDiscoveryRecommendations(assetType, assetId, 12)
      .then((rows) => {
        if (!cancelled) setItems(rows);
      })
      .catch(() => {
        if (!cancelled) {
          setErr('Could not load recommendations.');
          setItems([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [assetType, assetId]);

  if (err) {
    return (
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <p className="section-label">Similar assets</p>
        <p className="cell-muted" style={{ fontSize: '0.875rem' }}>
          {err}
        </p>
      </div>
    );
  }

  if (items === null) {
    return (
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <p className="section-label">Similar assets</p>
        <p className="cell-muted" style={{ fontSize: '0.875rem' }}>
          Loading…
        </p>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <p className="section-label">Similar assets</p>
        <p className="cell-muted" style={{ fontSize: '0.875rem' }}>
          No overlaps yet. Add shared tags with other catalog items to see tag-based recommendations here, or open{' '}
          <Link href="/discover">Discover</Link> for trending and recent assets.
        </p>
      </div>
    );
  }

  return (
    <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
      <p className="section-label">Similar assets</p>
      <p className="cell-muted" style={{ fontSize: '0.8125rem', marginBottom: '0.75rem' }}>
        Tag overlap across models, datasets, prompts, applications, tools, artifacts, and modules.
      </p>
      <ul className="recent-list" style={{ marginTop: 0 }}>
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
    </div>
  );
}
