'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  api,
  type BenchmarkPreset,
  type Dataset,
  type EvaluationRun,
  type Model,
  type Prompt,
} from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';

function mergeMetricsFromPreset(preset: BenchmarkPreset | null): Record<string, unknown> | undefined {
  if (!preset?.preset_config || typeof preset.preset_config !== 'object') return undefined;
  const dm = preset.preset_config.default_metrics;
  if (!dm || typeof dm !== 'object') return undefined;
  return { ...(dm as Record<string, unknown>) };
}

export default function EvaluationsPage() {
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [presets, setPresets] = useState<BenchmarkPreset[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [name, setName] = useState('');
  const [presetId, setPresetId] = useState('');
  const [modelId, setModelId] = useState('');
  const [datasetId, setDatasetId] = useState('');
  const [promptId, setPromptId] = useState('');
  const [passed, setPassed] = useState<boolean | ''>('');
  const [customSlug, setCustomSlug] = useState('');
  const [customPresetName, setCustomPresetName] = useState('');
  const [savePresetMsg, setSavePresetMsg] = useState('');

  const selectedPreset = useMemo(
    () => presets.find((p) => p.id === presetId) ?? null,
    [presets, presetId]
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [data, pr, ms, ds, ps] = await Promise.all([
          api.getEvaluationRuns(0, 50),
          api.getBenchmarkPresets().catch(() => [] as BenchmarkPreset[]),
          api.getModels(0, 100).catch(() => [] as Model[]),
          api.getDatasets(0, 100).catch(() => [] as Dataset[]),
          api.getPrompts(0, 100).catch(() => [] as Prompt[]),
        ]);
        if (!cancelled) {
          setRuns(data);
          setPresets(pr);
          setModels(ms);
          setDatasets(ds);
          setPrompts(ps);
        }
      } catch (e) {
        const msg = e instanceof Error ? e.message : '';
        if (!cancelled) {
          if (msg.includes('403') || msg.includes('Commercial')) {
            setError(
              'Evaluation runs require EDITION=enterprise. Use the Commercial edition to record benchmarks and eval results.'
            );
          } else {
            setError(msg || 'Failed to load evaluations');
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
      const metrics = mergeMetricsFromPreset(selectedPreset);
      const body = {
        name: name.trim(),
        benchmark_name: selectedPreset?.slug ?? selectedPreset?.name ?? undefined,
        model_id: modelId || undefined,
        dataset_id: datasetId || undefined,
        prompt_id: promptId || undefined,
        passed: passed === '' ? undefined : passed,
        metrics: metrics ?? undefined,
        details: selectedPreset
          ? { preset_id: selectedPreset.id, preset_name: selectedPreset.name }
          : undefined,
      };
      const created = await api.createEvaluationRun(body);
      setRuns((prev) => [created, ...prev]);
      setName('');
      setPresetId('');
      setModelId('');
      setDatasetId('');
      setPromptId('');
      setPassed('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create run');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSaveOrgPreset(e: React.FormEvent) {
    e.preventDefault();
    setSavePresetMsg('');
    const slug = customSlug.trim().toLowerCase();
    const pn = customPresetName.trim();
    if (!slug || !pn) return;
    try {
      await api.createBenchmarkPreset({
        slug,
        name: pn,
        preset_config: { default_metrics: {}, tags: ['custom'] },
      });
      const pr = await api.getBenchmarkPresets();
      setPresets(pr);
      setCustomSlug('');
      setCustomPresetName('');
      setSavePresetMsg('Saved org preset.');
    } catch (err) {
      setSavePresetMsg(err instanceof Error ? err.message : 'Could not save preset');
    }
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Evaluations' }]} />
      <header className="page-header">
        <h1 className="page-title">Evaluation runs</h1>
        <p className="page-subtitle">
          Benchmark presets, recorded runs, and lineage edges to models, datasets, and prompts (Commercial edition).
          Configure <code className="mono">EVAL_WEBHOOK_URL</code> on the API to receive{' '}
          <span className="mono">evaluation_run.created</span> / <span className="mono">.updated</span> events.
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
              Log an evaluation run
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
                  placeholder="e.g. nightly-rag-eval"
                  required
                />
              </label>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.8rem', marginBottom: 4 }}>
                  Benchmark preset
                </span>
                <select className="input" value={presetId} onChange={(ev) => setPresetId(ev.target.value)}>
                  <option value="">— None —</option>
                  {presets.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.organization_id ? `[org] ` : ''}
                      {p.name} ({p.slug})
                    </option>
                  ))}
                </select>
              </label>
              {selectedPreset?.description ? (
                <p className="cell-muted" style={{ fontSize: '0.85rem', margin: 0 }}>
                  {selectedPreset.description}
                </p>
              ) : null}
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
                  Prompt
                </span>
                <select className="input" value={promptId} onChange={(ev) => setPromptId(ev.target.value)}>
                  <option value="">— Optional —</option>
                  {prompts.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.8rem', marginBottom: 4 }}>
                  Passed
                </span>
                <select
                  className="input"
                  value={passed === '' ? '' : passed ? 'yes' : 'no'}
                  onChange={(ev) => {
                    const v = ev.target.value;
                    setPassed(v === '' ? '' : v === 'yes');
                  }}
                >
                  <option value="">— Unknown —</option>
                  <option value="yes">Yes</option>
                  <option value="no">No</option>
                </select>
              </label>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Saving…' : 'Create evaluation run'}
              </button>
            </form>
          </div>

          <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
            <h2 className="page-title" style={{ fontSize: '1.05rem', marginBottom: '0.5rem' }}>
              Save org benchmark preset
            </h2>
            <p className="cell-muted" style={{ fontSize: '0.85rem', marginTop: 0 }}>
              Editors can add presets scoped to your organization (slug must be unique per org).
            </p>
            <form onSubmit={handleSaveOrgPreset} style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'flex-end' }}>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                  Slug
                </span>
                <input className="input" value={customSlug} onChange={(ev) => setCustomSlug(ev.target.value)} placeholder="my-suite" />
              </label>
              <label>
                <span className="cell-muted" style={{ display: 'block', fontSize: '0.75rem' }}>
                  Display name
                </span>
                <input
                  className="input"
                  value={customPresetName}
                  onChange={(ev) => setCustomPresetName(ev.target.value)}
                  placeholder="My regression suite"
                />
              </label>
              <button type="submit" className="btn btn-ghost">
                Save preset
              </button>
            </form>
            {savePresetMsg ? <p className="cell-muted" style={{ fontSize: '0.85rem' }}>{savePresetMsg}</p> : null}
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Detail</th>
                  <th>Benchmark</th>
                  <th>Assets</th>
                  <th>Passed</th>
                  <th>Lineage</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {runs.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="cell-muted" style={{ padding: '1.5rem' }}>
                      No evaluation runs yet. Use the form above or{' '}
                      <code className="mono">POST /api/v1/evaluations/runs</code>.
                    </td>
                  </tr>
                ) : (
                  runs.map((r) => (
                    <tr key={r.id}>
                      <td className="mono">{r.name}</td>
                      <td>
                        <Link href={`/evaluations/${r.id}`} className="recent-list-link" style={{ fontSize: '0.8rem' }}>
                          Open
                        </Link>
                      </td>
                      <td>{r.benchmark_name ?? '—'}</td>
                      <td className="cell-muted" style={{ fontSize: '0.8rem' }}>
                        {[r.model_id && 'model', r.dataset_id && 'dataset', r.prompt_id && 'prompt']
                          .filter(Boolean)
                          .join(', ') || '—'}
                      </td>
                      <td>{r.passed === null ? '—' : r.passed ? 'Yes' : 'No'}</td>
                      <td style={{ fontSize: '0.8rem' }}>
                        {r.model_id ? (
                          <Link href={`/models/${r.model_id}`} className="recent-list-link">
                            Model graph
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="cell-muted"><DateTime value={r.created_at} /></td>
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
