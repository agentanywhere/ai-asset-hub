'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { api, type Dataset, type ExperimentRun, type Model, type Project } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';

export default function ExperimentsPage() {
  const [runs, setRuns] = useState<ExperimentRun[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [name, setName] = useState('');
  const [status, setStatus] = useState('pending');
  const [modelId, setModelId] = useState('');
  const [datasetId, setDatasetId] = useState('');
  const [projectId, setProjectId] = useState('');

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [data, ms, ds, pr] = await Promise.all([
          api.getExperimentRuns(0, 50),
          api.getModels(0, 100).catch(() => [] as Model[]),
          api.getDatasets(0, 100).catch(() => [] as Dataset[]),
          api.getEnterpriseProjects().catch(() => [] as Project[]),
        ]);
        if (!cancelled) {
          setRuns(data);
          setModels(ms);
          setDatasets(ds);
          setProjects(pr);
        }
      } catch (e) {
        const msg = e instanceof Error ? e.message : '';
        if (!cancelled) {
          if (msg.includes('403') || msg.includes('Commercial')) {
            setError(
              'Experiment tracking requires EDITION=enterprise. Start the API with enterprise edition to use this registry.'
            );
          } else {
            setError(msg || 'Failed to load experiments');
          }
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      const created = await api.createExperimentRun({
        name: name.trim(),
        status,
        model_id: modelId || undefined,
        dataset_id: datasetId || undefined,
        project_id: projectId || undefined,
      });
      setRuns((prev) => [created, ...prev]);
      setName('');
      setStatus('pending');
      setModelId('');
      setDatasetId('');
      setProjectId('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create run');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Experiments' }]} />
      <header className="page-header">
        <h1 className="page-title">Experiment runs</h1>
        <p className="page-subtitle">
          Training and tuning runs linked to models, datasets, and projects. Creating a run adds{' '}
          <strong>lineage edges</strong> so graphs centered on those assets include this experiment.
        </p>
      </header>

      {loading && <p className="cell-muted">Loading…</p>}
      {error && (
        <div className="card content-card" style={{ marginBottom: '1rem' }}>
          <p style={{ fontSize: '0.9rem' }}>{error}</p>
          <Link href="/help" className="btn btn-ghost" style={{ marginTop: '0.75rem' }}>
            Help
          </Link>
        </div>
      )}
      {!loading && !error && (
        <>
          <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
            <h2 className="page-title" style={{ fontSize: '1.1rem', marginBottom: '0.75rem' }}>
              Log an experiment run
            </h2>
            <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '0.75rem', maxWidth: 520 }}>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.8rem', marginBottom: 4 }}>
                  Run name
                </span>
                <input
                  className="input"
                  value={name}
                  onChange={(ev) => setName(ev.target.value)}
                  placeholder="e.g. finetune-epoch-12"
                  required
                />
              </label>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.8rem', marginBottom: 4 }}>
                  Status
                </span>
                <select className="input" value={status} onChange={(ev) => setStatus(ev.target.value)}>
                  <option value="pending">pending</option>
                  <option value="running">running</option>
                  <option value="completed">completed</option>
                  <option value="failed">failed</option>
                </select>
              </label>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.8rem', marginBottom: 4 }}>
                  Model
                </span>
                <select className="input" value={modelId} onChange={(ev) => setModelId(ev.target.value)}>
                  <option value="">— Optional —</option>
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.8rem', marginBottom: 4 }}>
                  Dataset
                </span>
                <select className="input" value={datasetId} onChange={(ev) => setDatasetId(ev.target.value)}>
                  <option value="">— Optional —</option>
                  {datasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.8rem', marginBottom: 4 }}>
                  Project
                </span>
                <select className="input" value={projectId} onChange={(ev) => setProjectId(ev.target.value)}>
                  <option value="">— Optional —</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Saving…' : 'Create experiment run'}
              </button>
            </form>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Detail</th>
                  <th>Status</th>
                  <th>Model</th>
                  <th>Dataset</th>
                  <th>Lineage</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {runs.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="cell-muted" style={{ padding: '1.5rem' }}>
                      No experiment runs yet. Use the form above or{' '}
                      <code className="mono">POST /api/v1/experiments/runs</code>.
                    </td>
                  </tr>
                ) : (
                  runs.map((r) => (
                    <tr key={r.id}>
                      <td className="mono">{r.name}</td>
                      <td>
                        <Link href={`/experiments/${r.id}`} className="recent-list-link" style={{ fontSize: '0.8rem' }}>
                          Open
                        </Link>
                      </td>
                      <td>{r.status}</td>
                      <td className="cell-muted">{r.model_id ?? '—'}</td>
                      <td className="cell-muted">{r.dataset_id ?? '—'}</td>
                      <td style={{ fontSize: '0.8rem' }}>
                        {r.model_id ? (
                          <Link href={`/models/${r.model_id}`} className="recent-list-link">
                            Open model graph
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="cell-muted"><DateTime value={r.updated_at} /></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
