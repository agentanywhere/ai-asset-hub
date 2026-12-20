'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { api, type LineageGraph } from '@/lib/api';
import { hrefForSearchResult } from '@/lib/assetRoutes';

export function LineagePanel({ centerType, centerId }: { centerType: string; centerId: string }) {
  const [graph, setGraph] = useState<LineageGraph | null>(null);
  const [err, setErr] = useState('');

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const g = await api.getLineageGraph(centerType, centerId);
        if (!cancelled) setGraph(g);
      } catch (e) {
        if (!cancelled) {
          const msg = e instanceof Error ? e.message : '';
          if (msg.includes('403') || msg.includes('Commercial')) {
            setErr('Lineage is available in the Commercial edition (EDITION=enterprise).');
          } else {
            setErr('Could not load lineage.');
          }
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [centerType, centerId]);

  if (err) {
    return (
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <p className="section-label" data-testid="lineage-panel-heading">
          Lineage
        </p>
        <p className="cell-muted" style={{ fontSize: '0.875rem' }}>
          {err}
        </p>
      </div>
    );
  }
  if (!graph || graph.edges.length === 0) {
    return null;
  }

  const exploreHref = `/lineage/explore?center_type=${encodeURIComponent(centerType)}&center_id=${encodeURIComponent(centerId)}`;

  return (
    <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
      <p className="section-label" data-testid="lineage-panel-heading">
        Lineage
      </p>
      <p style={{ margin: '0 0 0.75rem' }}>
        <Link href={exploreHref} className="recent-list-link" style={{ fontSize: '0.875rem' }}>
          Open lineage explorer
        </Link>
      </p>
      <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
        {graph.edges.map((e) => (
          <li key={e.id} className="cell-muted" style={{ fontSize: '0.875rem', marginBottom: '0.5rem' }}>
            <span className="mono">{e.from_asset_type}</span> → <span className="mono">{e.to_asset_type}</span> ({e.relation})
          </li>
        ))}
      </ul>
      <p className="cell-muted" style={{ fontSize: '0.8125rem', marginTop: '0.75rem' }}>
        Related assets:
      </p>
      <ul className="recent-list" style={{ marginTop: '0.5rem' }}>
        {graph.nodes.map((n) => {
          const href = hrefForSearchResult({ asset_type: n.asset_type, id: n.id });
          return (
            <li key={`${n.asset_type}-${n.id}`}>
              {href ? (
                <Link href={href} className="recent-list-link">
                  {n.name}
                </Link>
              ) : (
                <span>{n.name}</span>
              )}
              <span className="recent-list-meta">{n.asset_type}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
