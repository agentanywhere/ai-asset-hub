'use client';

import { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { api, type LineageGraph } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { hrefForSearchResult } from '@/lib/assetRoutes';

const ASSET_TYPES = [
  'model',
  'dataset',
  'prompt',
  'artifact',
  'application',
  'tool',
  'module',
  'experiment_run',
  'evaluation_run',
  'project',
];

function LineageExplorePage() {
  const sp = useSearchParams();
  const [centerType, setCenterType] = useState(sp.get('center_type') || 'model');
  const [centerId, setCenterId] = useState(sp.get('center_id') || '');
  const [graph, setGraph] = useState<LineageGraph | null>(null);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    if (!centerId.trim()) {
      setErr('Enter a center asset id.');
      setGraph(null);
      return;
    }
    setLoading(true);
    setErr('');
    try {
      const g = await api.getLineageGraph(centerType, centerId.trim());
      setGraph(g);
    } catch (e) {
      const msg = e instanceof Error ? e.message : '';
      if (msg.includes('403') || msg.includes('Commercial')) {
        setErr('Lineage requires EDITION=enterprise.');
      } else {
        setErr(msg || 'Could not load graph.');
      }
      setGraph(null);
    } finally {
      setLoading(false);
    }
  }, [centerType, centerId]);

  useEffect(() => {
    const id = sp.get('center_id')?.trim();
    const ty = sp.get('center_type') || 'model';
    if (!id) return;
    setCenterId(id);
    setCenterType(ty);
    let cancelled = false;
    void (async () => {
      setLoading(true);
      setErr('');
      try {
        const g = await api.getLineageGraph(ty, id);
        if (!cancelled) setGraph(g);
      } catch (e) {
        const msg = e instanceof Error ? e.message : '';
        if (!cancelled) {
          setErr(msg.includes('403') ? 'Lineage requires EDITION=enterprise.' : msg || 'Could not load graph.');
          setGraph(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [sp]);

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Lineage explorer' }]} />
      <header className="page-header">
        <h1 className="page-title">Lineage explorer</h1>
        <p className="page-subtitle">
          Inspect edges around any catalog node (models, datasets, experiment runs, evaluation runs, projects). Commercial edition.
        </p>
      </header>

      <div className="card content-card" style={{ marginBottom: '1rem' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'flex-end' }}>
          <label>
            <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>Center type</span>
            <select className="input" value={centerType} onChange={(e) => setCenterType(e.target.value)}>
              {ASSET_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          <label style={{ flex: '1 1 220px' }}>
            <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>Center id (UUID)</span>
            <input className="input" value={centerId} onChange={(e) => setCenterId(e.target.value)} placeholder="paste asset id" />
          </label>
          <button type="button" className="btn btn-primary" disabled={loading} onClick={() => void load()}>
            {loading ? 'Loading…' : 'Load graph'}
          </button>
        </div>
        {err && <p className="cell-muted" style={{ marginTop: '0.75rem' }}>{err}</p>}
      </div>

      {graph && (
        <>
          <div className="dashboard-panels" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))' }}>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Nodes ({graph.nodes.length})</span>
              </div>
              <div className="dashboard-panel-body">
                <ul className="recent-list" style={{ margin: 0 }}>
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
                        <span className="recent-list-meta mono">{n.asset_type}</span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            </div>
            <div className="dashboard-panel dashboard-panel--analytics">
              <div className="dashboard-panel-header dashboard-panel-header--neutral">
                <span>Edges ({graph.edges.length})</span>
              </div>
              <div className="dashboard-panel-body">
                <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                  {graph.edges.map((e) => (
                    <li key={e.id} className="cell-muted" style={{ fontSize: '0.85rem', marginBottom: '0.35rem' }}>
                      <span className="mono">{e.from_asset_type}</span> → <span className="mono">{e.to_asset_type}</span>{' '}
                      <span>({e.relation})</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </>
      )}
    </>
  );
}

export default function LineageExplorePageWrapped() {
  return (
    <Suspense fallback={<p className="cell-muted" style={{ padding: '1rem' }}>Loading lineage explorer…</p>}>
      <LineageExplorePage />
    </Suspense>
  );
}
