'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';
import { ModelCardEditor } from '@/components/asset/ModelCardEditor';
import { SovereigntyFields } from '@/components/asset/SovereigntyFields';

export default function NewModelPage() {
  const router = useRouter();
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [license, setLicense] = useState('');
  const [version, setVersion] = useState('1.0');
  const [framework, setFramework] = useState('');
  const [task, setTask] = useState('');
  const [modelCard, setModelCard] = useState<Record<string, unknown> | null>(null);
  const [sovereignty, setSovereignty] = useState<{
    jurisdiction?: string;
    data_residency_region?: string;
    sovereignty_class?: string;
    eu_ai_act_risk_category?: string;
    data_sensitivity?: string;
  }>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const body = {
        name: fields.name.trim(),
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        license: license.trim() || undefined,
        tags: fields.tags.length > 0 ? fields.tags : undefined,
        model_card: modelCard ?? undefined,
        ...sovereignty,
        initial_version: version.trim()
          ? { version: version.trim(), framework: framework.trim() || undefined, task: task.trim() || undefined }
          : undefined,
      };
      const data = await api.createModel(body);
      router.push(`/models/${data.id}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register model');
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <Link href="/models" className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← Models
        </Link>
        <h1 className="page-title">Register model</h1>
        <p className="page-subtitle">Add a new model to the registry.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 600 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields
            values={fields}
            onChange={(updates) => setFields((v) => ({ ...v, ...updates }))}
            disabled={loading}
            namePlaceholder="e.g. finance-risk-model"
          />

          <label className="label" htmlFor="nm-license">License</label>
          <input
            id="nm-license"
            className="input"
            value={license}
            onChange={(e) => setLicense(e.target.value)}
            placeholder="e.g. internal / Apache-2.0"
            style={{ marginBottom: '1rem' }}
            disabled={loading}
          />

          <p className="section-label" style={{ marginTop: '1.25rem', marginBottom: '0.75rem' }}>Sovereignty</p>
          <SovereigntyFields
            jurisdiction={sovereignty.jurisdiction}
            dataResidencyRegion={sovereignty.data_residency_region}
            sovereigntyClass={sovereignty.sovereignty_class}
            euAiActRiskCategory={sovereignty.eu_ai_act_risk_category}
            dataSensitivity={sovereignty.data_sensitivity}
            onChange={(updates) => setSovereignty((v) => ({ ...v, ...updates }))}
            disabled={loading}
          />

          <p className="section-label" style={{ marginTop: '1.5rem', marginBottom: '0.75rem' }}>Model card (optional)</p>
          <ModelCardEditor value={modelCard} onChange={setModelCard} disabled={loading} />

          <h3 style={{ fontSize: '0.95rem', fontWeight: 600, marginTop: '1.5rem', marginBottom: '0.75rem' }}>
            Initial version (optional)
          </h3>

          <label className="label" htmlFor="nm-version">Version</label>
          <input
            id="nm-version"
            className="input"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            placeholder="1.0"
            style={{ marginBottom: '1rem' }}
            disabled={loading}
          />

          <label className="label" htmlFor="nm-framework">Framework</label>
          <input
            id="nm-framework"
            className="input"
            value={framework}
            onChange={(e) => setFramework(e.target.value)}
            placeholder="e.g. pytorch"
            style={{ marginBottom: '1rem' }}
            disabled={loading}
          />

          <label className="label" htmlFor="nm-task">Task</label>
          <input
            id="nm-task"
            className="input"
            value={task}
            onChange={(e) => setTask(e.target.value)}
            placeholder="e.g. classification"
            style={{ marginBottom: '1rem' }}
            disabled={loading}
          />

          {error && (
            <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', fontWeight: 500 }}>
              {error}
            </p>
          )}
          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Registering…' : 'Register model'}
            </button>
            <Link href="/models" className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
