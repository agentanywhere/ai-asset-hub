'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { api, type ExperimentRun } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';

export default function ExperimentRunDetailPage() {
  const params = useParams();
  const id = typeof params.id === 'string' ? params.id : '';
  const [run, setRun] = useState<ExperimentRun | null>(null);
  const [err, setErr] = useState('');
  const [paramsJson, setParamsJson] = useState('{}');
  const [metricsJson, setMetricsJson] = useState('{}');
  const [status, setStatus] = useState('pending');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!id) return;
    let c = false;
    void api
      .getExperimentRun(id)
      .then((r) => {
        if (c) return;
        setRun(r);
        setStatus(r.status);
        setParamsJson(JSON.stringify(r.params ?? {}, null, 2));
        setMetricsJson(JSON.stringify(r.metrics ?? {}, null, 2));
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
    let paramsObj: Record<string, unknown>;
    let metricsObj: Record<string, unknown>;
    try {
      paramsObj = JSON.parse(paramsJson || '{}') as Record<string, unknown>;
      metricsObj = JSON.parse(metricsJson || '{}') as Record<string, unknown>;
    } catch {
      setErr('Params and metrics must be valid JSON objects.');
      return;
    }
    setBusy(true);
    setErr('');
    try {
      const updated = await api.patchExperimentRun(id, { status, params: paramsObj, metrics: metricsObj });
      setRun(updated);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Experiments', href: '/experiments' }, { label: 'Run' }]} />
      <header className="page-header">
        <h1 className="page-title">{run?.name ?? 'Experiment run'}</h1>
        <p className="page-subtitle">
          <Link href="/experiments" className="recent-list-link">
            ← All runs
          </Link>
          {run?.model_id && (
            <>
              {' · '}
              <Link href={`/models/${run.model_id}`} className="recent-list-link">
                Model lineage
              </Link>
            </>
          )}
          {' · '}
          <Link href={`/experiments/compare?ids=${encodeURIComponent(id)}`} className="recent-list-link">
            Compare (add more ids in URL)
          </Link>
        </p>
      </header>

      {err && (
        <div className="card content-card" style={{ marginBottom: '1rem' }}>
          <p>{err}</p>
        </div>
      )}

      {run && (
        <div className="card content-card" style={{ display: 'grid', gap: '0.75rem', maxWidth: 720 }}>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Status</span>
            <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="pending">pending</option>
              <option value="running">running</option>
              <option value="completed">completed</option>
              <option value="failed">failed</option>
            </select>
          </label>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Params (JSON)</span>
            <textarea className="input mono" rows={8} value={paramsJson} onChange={(e) => setParamsJson(e.target.value)} />
          </label>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Metrics (JSON)</span>
            <textarea className="input mono" rows={8} value={metricsJson} onChange={(e) => setMetricsJson(e.target.value)} />
          </label>
          <button type="button" className="btn btn-primary" style={{ justifySelf: 'start' }} disabled={busy} onClick={() => void save()}>
            {busy ? 'Saving…' : 'Save changes'}
          </button>
          <p className="cell-muted" style={{ fontSize: '0.8rem', margin: 0 }}>
            Compare multiple runs:{' '}
            <span className="mono">
              /experiments/compare?ids=
              {id},&lt;other-uuid&gt;
            </span>
          </p>
        </div>
      )}
    </>
  );
}
