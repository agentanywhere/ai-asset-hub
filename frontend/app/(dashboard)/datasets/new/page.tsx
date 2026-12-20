'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';

export default function NewDatasetPage() {
  const router = useRouter();
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [version, setVersion] = useState('1.0');
  const [dataType, setDataType] = useState('');
  const [format, setFormat] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setFieldErrors({});
    setLoading(true);
    try {
      const data = await api.createDataset({
        name: fields.name.trim(),
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        tags: fields.tags.length > 0 ? fields.tags : undefined,
        initial_version: version.trim()
          ? {
              version: version.trim(),
              type: dataType.trim() || undefined,
              format: format.trim() || undefined,
            }
          : undefined,
      });
      router.push(`/datasets/${data.id}`);
      router.refresh();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to register dataset';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <Link href="/datasets" className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← Datasets
        </Link>
        <h1 className="page-title">Register dataset</h1>
        <p className="page-subtitle">Add a new dataset to the catalogue.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 520 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields
            values={fields}
            onChange={(updates) => setFields((v) => ({ ...v, ...updates }))}
            disabled={loading}
            namePlaceholder="e.g. customer-transactions-q1"
            fieldErrors={fieldErrors}
          />

          <h3 style={{ fontSize: '0.95rem', fontWeight: 600, marginTop: '1.25rem', marginBottom: '0.75rem' }}>
            Initial version (optional)
          </h3>

          <label className="label" htmlFor="ds-version">Version</label>
          <input
            id="ds-version"
            className="input"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            placeholder="1.0"
            style={{ marginBottom: '1rem' }}
            disabled={loading}
          />

          <label className="label" htmlFor="ds-type">Type</label>
          <input
            id="ds-type"
            className="input"
            value={dataType}
            onChange={(e) => setDataType(e.target.value)}
            placeholder="e.g. tabular"
            style={{ marginBottom: '1rem' }}
            disabled={loading}
          />

          <label className="label" htmlFor="ds-format">Format</label>
          <input
            id="ds-format"
            className="input"
            value={format}
            onChange={(e) => setFormat(e.target.value)}
            placeholder="e.g. parquet"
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
              {loading ? 'Registering…' : 'Register dataset'}
            </button>
            <Link href="/datasets" className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
