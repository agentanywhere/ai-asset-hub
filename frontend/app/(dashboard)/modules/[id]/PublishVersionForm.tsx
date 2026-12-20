'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';

export function PublishVersionForm({ moduleId }: { moduleId: string }) {
  const router = useRouter();
  const [version, setVersion] = useState('1.0.0');
  const [changelog, setChangelog] = useState('');
  const [sbomJsonText, setSbomJsonText] = useState('');
  const [signatureB64, setSignatureB64] = useState('');
  const [signingKeyId, setSigningKeyId] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    let sbom_json: Record<string, unknown> | undefined;
    const raw = sbomJsonText.trim();
    if (raw) {
      try {
        sbom_json = JSON.parse(raw) as Record<string, unknown>;
      } catch {
        setError('SBOM field must be valid JSON (or leave empty).');
        return;
      }
    }
    setLoading(true);
    try {
      await api.publishModuleVersion(moduleId, {
        version: version.trim(),
        changelog: changelog.trim() || undefined,
        ...(sbom_json !== undefined ? { sbom_json } : {}),
        ...(signatureB64.trim() ? { signature_b64: signatureB64.trim() } : {}),
        ...(signingKeyId.trim() ? { signing_key_id: signingKeyId.trim() } : {}),
      });
      router.refresh();
      setChangelog('');
      setSbomJsonText('');
      setSignatureB64('');
      setSigningKeyId('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Publish failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
      <div style={{ display: 'grid', gridTemplateColumns: '160px 1fr auto', gap: '0.5rem', alignItems: 'end' }}>
        <div>
          <label className="label">Version</label>
          <input className="input" value={version} onChange={(e) => setVersion(e.target.value)} required />
        </div>
        <div>
          <label className="label">Changelog</label>
          <input className="input" value={changelog} onChange={(e) => setChangelog(e.target.value)} placeholder="Optional notes" />
        </div>
        <button type="submit" className="btn btn-primary" disabled={loading}>
          {loading ? 'Publishing…' : 'Publish version'}
        </button>
      </div>

      <details className="card" style={{ padding: '0.75rem 1rem', border: '1px solid var(--border)', borderRadius: 8 }}>
        <summary style={{ cursor: 'pointer', fontWeight: 600 }}>Supply chain (optional)</summary>
        <p className="help-muted" style={{ marginTop: '0.5rem', marginBottom: '0.75rem', fontSize: '0.8125rem' }}>
          Attach CycloneDX-style SBOM JSON and/or an Ed25519 detached signature (base64) over the message{' '}
          <code className="mono">sha256:&lt;checksum&gt;</code> after you upload the package (checksum is set on upload). Editors can update SBOM and signature later from each version row (<strong>Edit supply chain</strong>).
        </p>
        <div style={{ display: 'grid', gap: '0.5rem' }}>
          <div>
            <label className="label">SBOM JSON</label>
            <textarea
              className="input"
              rows={4}
              value={sbomJsonText}
              onChange={(e) => setSbomJsonText(e.target.value)}
              placeholder='{"bomFormat":"CycloneDX", ...}'
              style={{ width: '100%', fontFamily: 'monospace', fontSize: '0.75rem' }}
            />
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem' }}>
            <div>
              <label className="label">Signing key id</label>
              <input className="input" value={signingKeyId} onChange={(e) => setSigningKeyId(e.target.value)} placeholder="e.g. prod-signing-2026" />
            </div>
            <div>
              <label className="label">Signature (base64)</label>
              <input className="input" value={signatureB64} onChange={(e) => setSignatureB64(e.target.value)} placeholder="Detached Ed25519 sig" />
            </div>
          </div>
        </div>
      </details>

      {error && <span style={{ color: 'var(--danger)', fontSize: '0.8125rem' }}>{error}</span>}
    </form>
  );
}
