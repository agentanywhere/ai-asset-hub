'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Model } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';
import { ModelCardEditor } from '@/components/asset/ModelCardEditor';
import { SovereigntyFields } from '@/components/asset/SovereigntyFields';

export default function EditModelPage() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [model, setModel] = useState<Model | null>(null);
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [license, setLicense] = useState('');
  const [modelCard, setModelCard] = useState<Record<string, unknown> | null>(null);
  const [sovereignty, setSovereignty] = useState<{
    jurisdiction?: string;
    data_residency_region?: string;
    sovereignty_class?: string;
    eu_ai_act_risk_category?: string;
    data_sensitivity?: string;
  }>({});
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getModel(id)
      .then((m) => {
        setModel(m);
        setFields({ name: m.name, description: m.description ?? '', owner: m.owner ?? '', tags: m.tags ?? [] });
        setLicense(m.license ?? '');
        setModelCard(m.model_card ?? null);
        setSovereignty({
          jurisdiction: m.jurisdiction ?? undefined,
          data_residency_region: m.data_residency_region ?? undefined,
          sovereignty_class: m.sovereignty_class ?? undefined,
          eu_ai_act_risk_category: m.eu_ai_act_risk_category ?? undefined,
          data_sensitivity: m.data_sensitivity ?? undefined,
        });
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load model'))
      .finally(() => setLoading(false));
  }, [id]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaveError('');
    setSaving(true);
    try {
      await api.patchModel(id, {
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        license: license.trim() || undefined,
        tags: fields.tags,
        model_card: modelCard ?? undefined,
        eu_ai_act_risk_category: sovereignty.eu_ai_act_risk_category,
        governance_attestation: undefined,
      });
      router.push(`/models/${id}`);
      router.refresh();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to save');
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-muted" style={{ padding: '2rem' }}>Loading…</p>;
  if (loadError) return <p style={{ color: 'var(--danger)', padding: '2rem' }}>{loadError}</p>;
  if (!model) return <p className="text-muted" style={{ padding: '2rem' }}>Model not found.</p>;

  return (
    <>
      <header className="page-header">
        <Link href={`/models/${id}`} className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← {model.name}
        </Link>
        <h1 className="page-title">Edit model</h1>
        <p className="page-subtitle">Update metadata for {model.name}.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 600 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields
            values={fields}
            onChange={(updates) => setFields((v) => ({ ...v, ...updates }))}
            disabled={saving}
          />

          <div style={{ marginBottom: '1rem' }}>
            <label className="label" htmlFor="em-license">License</label>
            <input
              id="em-license"
              className="input"
              value={license}
              onChange={(e) => setLicense(e.target.value)}
              placeholder="e.g. internal / Apache-2.0"
              disabled={saving}
            />
          </div>

          <p className="section-label" style={{ marginTop: '1.5rem', marginBottom: '0.75rem' }}>Sovereignty</p>
          <SovereigntyFields
            jurisdiction={sovereignty.jurisdiction}
            dataResidencyRegion={sovereignty.data_residency_region}
            sovereigntyClass={sovereignty.sovereignty_class}
            euAiActRiskCategory={sovereignty.eu_ai_act_risk_category}
            dataSensitivity={sovereignty.data_sensitivity}
            onChange={(updates) => setSovereignty((v) => ({ ...v, ...updates }))}
            disabled={saving}
          />

          <p className="section-label" style={{ marginTop: '1.5rem', marginBottom: '0.75rem' }}>Model card</p>
          <ModelCardEditor
            value={modelCard}
            onChange={setModelCard}
            disabled={saving}
          />

          {saveError && (
            <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '1rem', marginTop: '1rem', fontWeight: 500 }}>
              {saveError}
            </p>
          )}

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? 'Saving…' : 'Save changes'}
            </button>
            <Link href={`/models/${id}`} className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
