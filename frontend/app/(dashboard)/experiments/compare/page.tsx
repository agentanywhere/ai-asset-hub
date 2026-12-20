'use client';

import { Suspense, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { api, type ExperimentRun } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';

function collectMetricKeys(runs: ExperimentRun[]): string[] {
  const s = new Set<string>();
  for (const r of runs) {
    const m = r.metrics;
    if (m && typeof m === 'object') Object.keys(m).forEach((k) => s.add(k));
  }
  return Array.from(s).sort();
}

function ExperimentComparePage() {
  const sp = useSearchParams();
  const ids = useMemo(
    () =>
      (sp.get('ids') || '')
        .split(',')
        .map((x) => x.trim())
        .filter(Boolean),
    [sp]
  );
  const [runs, setRuns] = useState<ExperimentRun[]>([]);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (ids.length === 0) {
      setRuns([]);
      return;
    }
    let c = false;
    setLoading(true);
    setErr('');
    void Promise.all(ids.map((id) => api.getExperimentRun(id)))
      .then((rows) => {
        if (!c) setRuns(rows);
      })
      .catch((e) => {
        if (!c) setErr(e instanceof Error ? e.message : 'Failed to load runs');
      })
      .finally(() => {
        if (!c) setLoading(false);
      });
    return () => {
      c = true;
    };
  }, [ids.join('|')]);

  const metricCols = collectMetricKeys(runs);

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Experiments', href: '/experiments' }, { label: 'Compare' }]} />
      <header className="page-header">
        <h1 className="page-title">Compare experiment runs</h1>
        <p className="page-subtitle">
          Pass comma-separated run ids in <span className="mono">?ids=</span>. Example:{' '}
          <span className="mono">/experiments/compare?ids=uuid1,uuid2</span>
        </p>
      </header>

      {loading && <p className="cell-muted">Loading…</p>}
      {err && (
        <div className="card content-card">
          <p>{err}</p>
        </div>
      )}

      {!loading && ids.length === 0 && (
        <div className="card content-card">
          <p className="content-card-body">No ids provided. Open from a run detail page or add query parameters.</p>
        </div>
      )}

      {!loading && runs.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Run</th>
                <th>Status</th>
                <th>Model</th>
                <th>Dataset</th>
                {metricCols.map((k) => (
                  <th key={k} className="mono" style={{ fontSize: '0.75rem' }}>
                    {k}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link href={`/experiments/${r.id}`} className="recent-list-link mono" style={{ fontSize: '0.8rem' }}>
                      {r.name}
                    </Link>
                  </td>
                  <td>{r.status}</td>
                  <td className="cell-muted mono" style={{ fontSize: '0.75rem' }}>
                    {r.model_id?.slice(0, 8) ?? '—'}…
                  </td>
                  <td className="cell-muted mono" style={{ fontSize: '0.75rem' }}>
                    {r.dataset_id?.slice(0, 8) ?? '—'}…
                  </td>
                  {metricCols.map((k) => (
                    <td key={k} className="cell-muted mono" style={{ fontSize: '0.75rem' }}>
                      {r.metrics && typeof r.metrics[k] !== 'undefined' ? String(r.metrics[k]) : '—'}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export default function ExperimentComparePageWrapped() {
  return (
    <Suspense fallback={<p className="cell-muted" style={{ padding: '1rem' }}>Loading comparison…</p>}>
      <ExperimentComparePage />
    </Suspense>
  );
}
