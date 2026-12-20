'use client';

import { useState } from 'react';
import { api, type AuditExportFilters } from '@/lib/api';

export function AuditPdfDownloadButton({ filters }: { filters?: AuditExportFilters }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function download() {
    setErr(null);
    setBusy(true);
    try {
      const blob = await api.downloadAuditPdf(filters ?? { limit: 500 });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'audit-export.pdf';
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Download failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'inline-flex', flexDirection: 'column', gap: '0.25rem' }}>
      <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => void download()}>
        {busy ? 'Preparing…' : `Download PDF (${filters?.limit ?? 500} rows)`}
      </button>
      {err && <span className="text-muted" style={{ fontSize: '0.75rem' }}>{err}</span>}
    </div>
  );
}
