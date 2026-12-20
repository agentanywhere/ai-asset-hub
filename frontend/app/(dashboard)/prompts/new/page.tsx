'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import { AssetFormFields, type AssetFormValues } from '@/components/asset/AssetFormFields';

export default function NewPromptPage() {
  const router = useRouter();
  const [fields, setFields] = useState<AssetFormValues>({ name: '', description: '', owner: '', tags: [] });
  const [version, setVersion] = useState('1.0');
  const [template, setTemplate] = useState('');
  const [variablesStr, setVariablesStr] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const variables = variablesStr.trim()
        ? variablesStr.split(',').map((v) => v.trim()).filter(Boolean)
        : undefined;

      const data = await api.createPrompt({
        name: fields.name.trim(),
        description: fields.description.trim() || undefined,
        owner: fields.owner.trim() || undefined,
        tags: fields.tags.length > 0 ? fields.tags : undefined,
        initial_version:
          version.trim() && template.trim()
            ? { version: version.trim(), template: template.trim(), variables }
            : undefined,
      });
      router.push(`/prompts/${data.id}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register prompt');
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <Link href="/prompts" className="text-muted" style={{ fontSize: '0.9rem', marginBottom: '0.5rem', display: 'inline-block' }}>
          ← Prompts
        </Link>
        <h1 className="page-title">Register prompt</h1>
        <p className="page-subtitle">Add a new prompt template to the catalogue.</p>
      </header>

      <div className="card" style={{ padding: '1.5rem', maxWidth: 560 }}>
        <form onSubmit={handleSubmit}>
          <AssetFormFields
            values={fields}
            onChange={(updates) => setFields((v) => ({ ...v, ...updates }))}
            disabled={loading}
            namePlaceholder="e.g. customer-support-v2"
          />

          <h3 style={{ fontSize: '0.95rem', fontWeight: 600, marginTop: '1.25rem', marginBottom: '0.75rem' }}>
            Initial version (optional)
          </h3>

          <label className="label" htmlFor="pt-version">Version</label>
          <input
            id="pt-version"
            className="input"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            placeholder="1.0"
            style={{ marginBottom: '1rem' }}
            disabled={loading}
          />

          <label className="label" htmlFor="pt-template">Template</label>
          <textarea
            id="pt-template"
            className="input"
            value={template}
            onChange={(e) => setTemplate(e.target.value)}
            placeholder="You are a helpful assistant. Given the context: {{context}}, answer: {{question}}"
            style={{ marginBottom: '1rem', minHeight: 120 }}
            disabled={loading}
          />

          <label className="label" htmlFor="pt-variables">Variables (comma-separated)</label>
          <input
            id="pt-variables"
            className="input"
            value={variablesStr}
            onChange={(e) => setVariablesStr(e.target.value)}
            placeholder="context, question"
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
              {loading ? 'Registering…' : 'Register prompt'}
            </button>
            <Link href="/prompts" className="btn btn-ghost">
              Cancel
            </Link>
          </div>
        </form>
      </div>
    </>
  );
}
