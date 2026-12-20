'use client';

import { useState } from 'react';
import { api } from '@/lib/api';

export function ModuleExportButton() {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function download(format: 'json' | 'csv') {
    setErr(null);
    setBusy(true);
    try {
      const blob = await api.downloadModuleExport(format);
      const name = format === 'csv' ? 'module-inventory.csv' : 'module-inventory.json';
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Export failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'inline-flex', flexDirection: 'column', gap: '0.25rem' }}>
      <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void download('json')}>
          {busy ? '…' : 'Export JSON'}
        </button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void download('csv')}>
          {busy ? '…' : 'Export CSV'}
        </button>
      </div>
      {err && <span className="text-muted" style={{ fontSize: '0.75rem' }}>{err}</span>}
    </div>
  );
}
