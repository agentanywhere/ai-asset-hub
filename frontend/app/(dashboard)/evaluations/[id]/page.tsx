'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { api, type EvaluationRun } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';

export default function EvaluationRunDetailPage() {
  const params = useParams();
  const id = typeof params.id === 'string' ? params.id : '';
  const [run, setRun] = useState<EvaluationRun | null>(null);
  const [err, setErr] = useState('');
  const [metricsJson, setMetricsJson] = useState('{}');
  const [detailsJson, setDetailsJson] = useState('{}');
  const [passed, setPassed] = useState<boolean | ''>('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!id) return;
    let c = false;
    void api
      .getEvaluationRun(id)
      .then((r) => {
        if (c) return;
        setRun(r);
        setPassed(r.passed === null || r.passed === undefined ? '' : r.passed);
        setMetricsJson(JSON.stringify(r.metrics ?? {}, null, 2));
        setDetailsJson(JSON.stringify(r.details ?? {}, null, 2));
      })
      .catch((e) => {
        if (!c) setErr(e instanceof Error ? e.message : 'Not found');
      });
    return () => {
      c = true;
    };
  }, [id]);

  async function save() {
    if (!id) return;
    let metricsObj: Record<string, unknown>;
    let detailsObj: Record<string, unknown>;
    try {
      metricsObj = JSON.parse(metricsJson || '{}') as Record<string, unknown>;
      detailsObj = JSON.parse(detailsJson || '{}') as Record<string, unknown>;
    } catch {
      setErr('Metrics and details must be valid JSON.');
      return;
    }
    setBusy(true);
    setErr('');
    try {
      const updated = await api.patchEvaluationRun(id, {
        passed: passed === '' ? undefined : passed,
        metrics: metricsObj,
        details: detailsObj,
      });
      setRun(updated);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Evaluations', href: '/evaluations' }, { label: 'Run' }]} />
      <header className="page-header">
        <h1 className="page-title">{run?.name ?? 'Evaluation run'}</h1>
        <p className="page-subtitle">
          <Link href="/evaluations" className="recent-list-link">
            ← All evaluations
          </Link>
          {run?.model_id && (
            <>
              {' · '}
              <Link href={`/models/${run.model_id}`} className="recent-list-link">
                Model lineage
              </Link>
            </>
          )}
        </p>
      </header>

      {err && (
        <div className="card content-card" style={{ marginBottom: '1rem' }}>
          <p>{err}</p>
        </div>
      )}

      {run && (
        <div className="card content-card" style={{ display: 'grid', gap: '0.75rem', maxWidth: 720 }}>
          <p className="cell-muted" style={{ margin: 0 }}>
            Benchmark: <strong>{run.benchmark_name ?? '—'}</strong>
          </p>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Passed</span>
            <select
              className="input"
              value={passed === '' ? '' : passed ? 'yes' : 'no'}
              onChange={(e) => {
                const v = e.target.value;
                setPassed(v === '' ? '' : v === 'yes');
              }}
            >
              <option value="">Unknown</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </label>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Metrics (JSON)</span>
            <textarea className="input mono" rows={8} value={metricsJson} onChange={(e) => setMetricsJson(e.target.value)} />
          </label>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Details (JSON)</span>
            <textarea className="input mono" rows={6} value={detailsJson} onChange={(e) => setDetailsJson(e.target.value)} />
          </label>
          <button type="button" className="btn btn-primary" style={{ justifySelf: 'start' }} disabled={busy} onClick={() => void save()}>
            {busy ? 'Saving…' : 'Save changes'}
          </button>
        </div>
      )}
    </>
  );
}
