'use client';

import { useEffect, useState } from 'react';
import { api, type IntegrationSource } from '@/lib/api';

/** Push this Hub model’s metadata to a configured MLflow integration source. */
export function MlflowPushButton({ modelId }: { modelId: string }) {
  const [sources, setSources] = useState<IntegrationSource[]>([]);
  const [sourceId, setSourceId] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState('');
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void api
      .getIntegrationSources()
      .then((rows) => {
        if (cancelled) return;
        const mlflow = rows.filter((s) => (s.kind || '').toLowerCase() === 'mlflow');
        setSources(mlflow);
        if (mlflow[0]) setSourceId(mlflow[0].id);
      })
      .catch(() => {
        if (!cancelled) setUnavailable(true);
      });
    return () => { cancelled = true; };
  }, []);

  if (unavailable) return null;
  if (sources.length === 0) return null;

  async function handlePush() {
    if (!sourceId) return;
    setLoading(true);
    setError('');
    setResult('');
    try {
      const res = await api.outboundPushModelToMlflow(sourceId, modelId);
      setResult(
        res.mlflow_registered_model_name
          ? `Pushed as ${res.mlflow_registered_model_name} (${res.status})`
          : `Push ${res.status}`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Push failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
      <p className="section-label">MLflow outbound</p>
      <p className="cell-muted" style={{ fontSize: '0.875rem', marginBottom: '0.75rem' }}>
        Register this model’s metadata with an MLflow integration source configured under Admin → Governance.
      </p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
        <label className="label" htmlFor="mlflow-source" style={{ margin: 0 }}>Source</label>
        <select
          id="mlflow-source"
          className="input"
          style={{ width: 260, marginBottom: 0 }}
          value={sourceId}
          onChange={(e) => setSourceId(e.target.value)}
          aria-label="MLflow integration source"
          disabled={loading}
        >
          {sources.map((s) => (
            <option key={s.id} value={s.id}>{s.name || s.id}</option>
          ))}
        </select>
        <button type="button" className="btn btn-ghost" style={{ fontSize: '0.8125rem' }} onClick={() => void handlePush()} disabled={loading || !sourceId}>
          {loading ? 'Pushing…' : 'Push to MLflow'}
        </button>
      </div>
      {result && <p role="status" style={{ fontSize: '0.8125rem', color: 'var(--verify-ok)', marginTop: '0.5rem' }}>{result}</p>}
      {error && <p role="alert" style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginTop: '0.5rem' }}>{error}</p>}
    </div>
  );
}
