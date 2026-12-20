'use client';

import { useState } from 'react';
import { api } from '@/lib/api';

export function PromptPreviewPanel({ promptId }: { promptId: string }) {
  const [jsonVars, setJsonVars] = useState('{}');
  const [version, setVersion] = useState('');
  const [rendered, setRendered] = useState('');
  const [versionUsed, setVersionUsed] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function runPreview() {
    setError('');
    setLoading(true);
    setRendered('');
    try {
      let variables: Record<string, string> = {};
      const t = jsonVars.trim();
      if (t) {
        variables = JSON.parse(t) as Record<string, string>;
      }
      const res = await api.previewPrompt(promptId, {
        variables,
        version: version.trim() || undefined,
      });
      setRendered(res.rendered);
      setVersionUsed(res.version_used);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Preview failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
      <p className="section-label">Prompt test (template fill)</p>
      <p className="cell-muted" style={{ fontSize: '0.8125rem', marginBottom: '0.75rem' }}>
        Provide JSON for <code className="mono">{'{{variable}}'}</code> placeholders. Does not call an LLM.
      </p>
      <label className="label">Variables (JSON object)</label>
      <textarea className="input mono" value={jsonVars} onChange={(e) => setJsonVars(e.target.value)} rows={4} style={{ marginBottom: '0.75rem' }} />
      <label className="label">Version (optional)</label>
      <input className="input" value={version} onChange={(e) => setVersion(e.target.value)} placeholder="Leave empty for latest" style={{ marginBottom: '0.75rem' }} />
      {error && <p style={{ color: 'var(--danger)', fontSize: '0.8125rem', marginBottom: '0.5rem' }}>{error}</p>}
      <button type="button" className="btn btn-primary" onClick={runPreview} disabled={loading} style={{ marginBottom: '1rem' }}>
        {loading ? 'Rendering…' : 'Run preview'}
      </button>
      {rendered && (
        <>
          <p className="cell-muted" style={{ fontSize: '0.8125rem' }}>
            Version used: <span className="mono">{versionUsed}</span>
          </p>
          <pre className="mono" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontSize: '0.875rem', marginTop: '0.5rem' }}>
            {rendered}
          </pre>
        </>
      )}
    </div>
  );
}
