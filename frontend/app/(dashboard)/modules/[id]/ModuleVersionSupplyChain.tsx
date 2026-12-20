'use client';

import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { api, type ModuleVersion } from '@/lib/api';

function sbomSummary(sbom: Record<string, unknown>): string {
  const fmt = sbom.bomFormat ?? sbom.BOMFormat;
  const ver = sbom.specVersion;
  const comps = sbom.components;
  const n = Array.isArray(comps) ? comps.length : null;
  const meta = sbom.metadata as Record<string, unknown> | undefined;
  const comp = meta?.component as Record<string, unknown> | undefined;
  const name = comp?.name ?? comp?.['bom-ref'];
  const parts: string[] = [];
  if (fmt) parts.push(String(fmt));
  if (ver) parts.push(`spec ${ver}`);
  if (n != null) parts.push(`${n} component(s)`);
  if (name) parts.push(`root: ${String(name)}`);
  return parts.join(' · ') || 'Custom JSON manifest';
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      return true;
    } catch {
      return false;
    }
  }
}

function CopyButton({ label, text }: { label: string; text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="btn btn-ghost"
      style={{ fontSize: '0.7rem', padding: '0.15rem 0.45rem' }}
      onClick={() => {
        void copyText(text).then((ok) => {
          setDone(ok);
          setTimeout(() => setDone(false), 2000);
        });
      }}
    >
      {done ? 'Copied' : label}
    </button>
  );
}

export function ModuleVersionSupplyChain({
  moduleId,
  v,
  canEditSupplyChain,
}: {
  moduleId: string;
  v: ModuleVersion;
  canEditSupplyChain: boolean;
}) {
  const hasSbom = Boolean(v.sbom_json && typeof v.sbom_json === 'object');
  const hasSig = Boolean(v.signature_b64?.trim());
  const hasChecksum = Boolean(v.checksum_sha256?.trim());
  const signedMessage = hasChecksum ? `sha256:${v.checksum_sha256}` : '';

  const badges = (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', alignItems: 'center' }}>
      <span
        className="badge"
        style={{
          opacity: hasChecksum ? 1 : 0.45,
          fontSize: '0.65rem',
          border: '1px solid var(--border-subtle)',
        }}
        title="SHA-256 of uploaded package"
      >
        Checksum
      </span>
      <span
        className="badge"
        style={{
          opacity: hasSbom ? 1 : 0.45,
          fontSize: '0.65rem',
          border: '1px solid var(--border-subtle)',
        }}
      >
        SBOM
      </span>
      <span
        className="badge"
        style={{
          opacity: hasSig ? 1 : 0.45,
          fontSize: '0.65rem',
          border: '1px solid var(--border-subtle)',
        }}
      >
        Signature
      </span>
    </div>
  );

  return (
    <div style={{ fontSize: '0.75rem', maxWidth: 420 }}>
      {badges}
      <SupplyChainReadPanel v={v} signedMessage={signedMessage} hasChecksum={hasChecksum} hasSig={hasSig} />
      {canEditSupplyChain ? <SupplyChainEdit moduleId={moduleId} v={v} /> : null}
      {hasChecksum && hasSig ? (
        <VerifyPanel moduleId={moduleId} versionId={v.id} signedMessage={signedMessage} />
      ) : hasSig && !hasChecksum ? (
        <p className="cell-muted" style={{ marginTop: '0.35rem', fontSize: '0.7rem', marginBottom: 0 }}>
          Signature stored; upload a package to compute checksum before verification.
        </p>
      ) : null}
    </div>
  );
}

function SupplyChainReadPanel({
  v,
  signedMessage,
  hasChecksum,
  hasSig,
}: {
  v: ModuleVersion;
  signedMessage: string;
  hasChecksum: boolean;
  hasSig: boolean;
}) {
  const [open, setOpen] = useState(false);
  const summary = useMemo(() => {
    if (!v.sbom_json || typeof v.sbom_json !== 'object') return null;
    return sbomSummary(v.sbom_json as Record<string, unknown>);
  }, [v.sbom_json]);

  const sigPreview =
    v.signature_b64 && v.signature_b64.length > 28
      ? `${v.signature_b64.slice(0, 14)}…${v.signature_b64.slice(-12)}`
      : v.signature_b64 ?? '';

  if (!hasChecksum && !v.sbom_json && !hasSig && !v.signing_key_id) {
    return (
      <p data-testid="supply-chain" className="cell-muted" style={{ marginTop: '0.35rem', marginBottom: 0, fontSize: '0.7rem' }}>
        No supply-chain metadata yet.
      </p>
    );
  }

  return (
    <div data-testid="supply-chain" style={{ marginTop: '0.45rem' }}>
      <button
        type="button"
        className="btn btn-ghost"
        style={{ fontSize: '0.72rem', padding: '0.25rem 0.5rem' }}
        onClick={() => setOpen(!open)}
      >
        {open ? 'Hide supply chain details' : 'View supply chain'}
      </button>
      {open && (
        <div
          className="card content-card"
          style={{
            marginTop: '0.5rem',
            padding: '0.65rem 0.75rem',
            border: '1px solid var(--border-subtle)',
          }}
        >
          {hasChecksum ? (
            <div style={{ marginBottom: '0.65rem' }}>
              <div style={{ fontWeight: 600, fontSize: '0.68rem', marginBottom: '0.25rem' }}>Package checksum</div>
              <code className="mono" style={{ fontSize: '0.68rem', wordBreak: 'break-all', display: 'block' }}>
                {v.checksum_sha256}
              </code>
              <CopyButton label="Copy checksum" text={v.checksum_sha256 ?? ''} />
            </div>
          ) : null}

          {signedMessage ? (
            <div style={{ marginBottom: '0.65rem' }}>
              <div style={{ fontWeight: 600, fontSize: '0.68rem', marginBottom: '0.25rem' }}>
                Signed message (UTF-8)
              </div>
              <p className="help-muted" style={{ margin: '0 0 0.35rem', fontSize: '0.68rem' }}>
                Ed25519 signatures must cover exactly this string — prefix <code className="mono">sha256:</code> plus the
                hex digest above.
              </p>
              <code className="mono" style={{ fontSize: '0.68rem', wordBreak: 'break-all', display: 'block' }}>
                {signedMessage}
              </code>
              <CopyButton label="Copy signed message" text={signedMessage} />
            </div>
          ) : null}

          {v.signing_key_id ? (
            <div style={{ marginBottom: '0.65rem' }}>
              <div style={{ fontWeight: 600, fontSize: '0.68rem', marginBottom: '0.2rem' }}>Signing key id</div>
              <code className="mono" style={{ fontSize: '0.68rem' }}>
                {v.signing_key_id}
              </code>
            </div>
          ) : null}

          {summary ? (
            <div style={{ marginBottom: '0.5rem' }}>
              <div style={{ fontWeight: 600, fontSize: '0.68rem', marginBottom: '0.2rem' }}>SBOM summary</div>
              <span className="cell-muted" style={{ fontSize: '0.7rem' }}>
                {summary}
              </span>
            </div>
          ) : null}

          {v.sbom_json && typeof v.sbom_json === 'object' ? (
            <div style={{ marginBottom: hasSig ? '0.65rem' : 0 }}>
              <div style={{ fontWeight: 600, fontSize: '0.68rem', marginBottom: '0.25rem' }}>SBOM JSON</div>
              <pre
                className="mono"
                style={{
                  margin: 0,
                  padding: '0.5rem',
                  fontSize: '0.65rem',
                  maxHeight: 220,
                  overflow: 'auto',
                  background: 'var(--surface-elevated)',
                  borderRadius: 6,
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                }}
              >
                {JSON.stringify(v.sbom_json, null, 2)}
              </pre>
              <CopyButton label="Copy SBOM JSON" text={JSON.stringify(v.sbom_json)} />
            </div>
          ) : null}

          {hasSig ? (
            <div>
              <div style={{ fontWeight: 600, fontSize: '0.68rem', marginBottom: '0.25rem' }}>
                Detached signature (base64)
              </div>
              <code className="mono" style={{ fontSize: '0.65rem', wordBreak: 'break-all', display: 'block' }}>
                {sigPreview}
              </code>
              <CopyButton label="Copy full signature" text={v.signature_b64 ?? ''} />
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}

function SupplyChainEdit({ moduleId, v }: { moduleId: string; v: ModuleVersion }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [sbomJsonText, setSbomJsonText] = useState('');
  const [signatureB64, setSignatureB64] = useState('');
  const [signingKeyId, setSigningKeyId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    setError('');
    setSbomJsonText(v.sbom_json ? JSON.stringify(v.sbom_json, null, 2) : '');
    setSignatureB64(v.signature_b64 ?? '');
    setSigningKeyId(v.signing_key_id ?? '');
  }, [open, v]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    let sbom_json: Record<string, unknown> | null = null;
    const raw = sbomJsonText.trim();
    if (raw) {
      try {
        sbom_json = JSON.parse(raw) as Record<string, unknown>;
      } catch {
        setError('SBOM must be valid JSON or empty.');
        return;
      }
    }
    setBusy(true);
    try {
      await api.patchModuleSupplyChain(moduleId, v.id, {
        sbom_json,
        signature_b64: signatureB64.trim() ? signatureB64.trim() : null,
        signing_key_id: signingKeyId.trim() ? signingKeyId.trim() : null,
      });
      setOpen(false);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: '0.5rem' }}>
      <button
        type="button"
        className="btn btn-ghost"
        style={{ fontSize: '0.75rem', padding: '0.25rem 0.5rem' }}
        onClick={() => setOpen(!open)}
      >
        {open ? 'Cancel edit' : 'Edit supply chain'}
      </button>
      {open && (
        <form onSubmit={(e) => void save(e)} style={{ marginTop: '0.5rem', display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
          <p className="help-muted" style={{ margin: 0, fontSize: '0.68rem' }}>
            After upload, checksum is fixed. Re-sign offline over{' '}
            <code className="mono">sha256:&lt;hex&gt;</code> then paste the detached Ed25519 signature (base64).
          </p>
          <label className="label" style={{ fontSize: '0.7rem' }}>
            SBOM JSON (empty clears)
          </label>
          <textarea
            className="input"
            rows={5}
            value={sbomJsonText}
            onChange={(e) => setSbomJsonText(e.target.value)}
            style={{ width: '100%', fontFamily: 'monospace', fontSize: '0.7rem' }}
          />
          <label className="label" style={{ fontSize: '0.7rem' }}>
            Signing key id (opaque label for consumers)
          </label>
          <input
            className="input"
            value={signingKeyId}
            onChange={(e) => setSigningKeyId(e.target.value)}
            placeholder="e.g. cosign://myproj/key-2026"
            style={{ fontSize: '0.75rem' }}
          />
          <label className="label" style={{ fontSize: '0.7rem' }}>
            Detached signature (base64)
          </label>
          <textarea
            className="input"
            rows={3}
            value={signatureB64}
            onChange={(e) => setSignatureB64(e.target.value)}
            placeholder="Base64-encoded Ed25519 signature"
            style={{ fontFamily: 'monospace', fontSize: '0.7rem' }}
          />
          {error ? <p style={{ fontSize: '0.75rem', color: 'var(--danger)' }}>{error}</p> : null}
          <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>
            {busy ? 'Saving…' : 'Save supply chain'}
          </button>
        </form>
      )}
    </div>
  );
}

function VerifyPanel({
  moduleId,
  versionId,
  signedMessage,
}: {
  moduleId: string;
  versionId: string;
  signedMessage: string;
}) {
  const [open, setOpen] = useState(false);
  const [pem, setPem] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ valid: boolean; message?: string; detail?: string | null } | null>(null);

  async function runVerify() {
    setBusy(true);
    setResult(null);
    try {
      const r = await api.verifyModuleVersionSignature(moduleId, versionId, {
        public_key_pem: pem.trim(),
        algorithm: 'ed25519',
      });
      setResult({
        valid: r.valid,
        message: r.message || undefined,
        detail: r.detail ?? undefined,
      });
    } catch (e) {
      setResult({ valid: false, detail: e instanceof Error ? e.message : 'Request failed' });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: '0.55rem' }}>
      <button
        type="button"
        className="btn btn-ghost"
        style={{ fontSize: '0.75rem', padding: '0.25rem 0.5rem' }}
        onClick={() => setOpen(!open)}
      >
        {open ? 'Hide verification' : 'Verify signature'}
      </button>
      {open && (
        <div
          style={{
            marginTop: '0.5rem',
            padding: '0.65rem 0.75rem',
            border: '1px solid var(--border-subtle)',
            borderRadius: 8,
            background: 'var(--surface-muted)',
          }}
        >
          <p className="help-muted" style={{ margin: '0 0 0.5rem', fontSize: '0.68rem', lineHeight: 1.45 }}>
            Paste the <strong>Ed25519 public key</strong> (PEM) that corresponds to the private key used to sign. The API
            verifies the stored base64 signature against the exact message{' '}
            <code className="mono" style={{ fontSize: '0.65rem' }}>
              {signedMessage}
            </code>
            .
          </p>
          <label className="label" style={{ fontSize: '0.7rem' }}>
            Public key (PEM)
          </label>
          <textarea
            className="input"
            rows={6}
            value={pem}
            onChange={(e) => setPem(e.target.value)}
            placeholder={
              '-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA...\n-----END PUBLIC KEY-----'
            }
            style={{ fontFamily: 'monospace', fontSize: '0.68rem', width: '100%' }}
          />
          <button type="button" className="btn btn-primary btn-sm" disabled={busy || !pem.trim()} onClick={() => void runVerify()}>
            {busy ? 'Verifying…' : 'Run verification'}
          </button>
          {result ? (
            <div
              style={{
                marginTop: '0.55rem',
                padding: '0.45rem 0.55rem',
                borderRadius: 6,
                fontSize: '0.72rem',
                background: result.valid ? 'var(--supply-valid-bg)' : 'var(--supply-invalid-bg)',
                border: `1px solid ${result.valid ? 'rgba(39,174,96,0.35)' : 'rgba(231,76,60,0.35)'}`,
              }}
            >
              {result.valid ? (
                <>
                  <strong>Signature valid.</strong>
                  {result.message ? (
                    <div style={{ marginTop: '0.35rem' }}>
                      <span className="cell-muted">Signed payload confirmed:</span>{' '}
                      <code className="mono" style={{ fontSize: '0.68rem' }}>
                        {result.message}
                      </code>
                    </div>
                  ) : null}
                </>
              ) : (
                <>
                  <strong>Verification failed.</strong>
                  <div style={{ marginTop: '0.25rem', color: 'var(--danger)' }}>{result.detail ?? 'Unknown error'}</div>
                </>
              )}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
