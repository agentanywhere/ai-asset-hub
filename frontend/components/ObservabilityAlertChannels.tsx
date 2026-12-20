'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

export function ObservabilityAlertChannels() {
  const [runtime, setRuntime] = useState<Awaited<ReturnType<typeof api.getObservabilityRuntime>> | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let c = false;
    void api.getObservabilityRuntime().then((r) => {
      if (!c) setRuntime(r);
    });
    return () => {
      c = true;
    };
  }, []);

  async function sendTest() {
    setBusy(true);
    setErr(null);
    setResult(null);
    try {
      const r = await api.postObservabilityNotificationTest({
        summary: 'AI Asset Hub Alertmanager/PagerDuty wiring test',
        description: 'Triggered from Observability UI (admin).',
      });
      setResult(JSON.stringify(r, null, 2));
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dashboard-section">
      <div className="dashboard-section-head">
        <h2 className="dashboard-section-title">Alert channels</h2>
        <p className="dashboard-section-desc">
          When <span className="mono">ALERTMANAGER_WEBHOOK_URL</span> and/or{' '}
          <span className="mono">PAGERDUTY_INTEGRATION_KEY</span> are set on the API process, admins can POST a test payload (Alertmanager
          alert array shape + PagerDuty Events v2).
        </p>
      </div>
      <div className="card content-card">
        <p style={{ fontSize: '0.85rem', marginTop: 0 }} className="cell-muted">
          Alertmanager configured:{' '}
          <strong>{runtime?.alertmanager_webhook_configured ? 'yes' : 'no'}</strong>
          {' · '}
          PagerDuty key configured: <strong>{runtime?.pagerduty_integration_configured ? 'yes' : 'no'}</strong>
        </p>
        <button type="button" className="btn btn-primary btn-sm" style={{ marginTop: '0.5rem' }} disabled={busy} onClick={() => void sendTest()}>
          {busy ? 'Sending…' : 'Send test notification'}
        </button>
        {err && <p style={{ color: 'var(--danger)', fontSize: '0.85rem' }}>{err}</p>}
        {result && (
          <pre className="mono" style={{ fontSize: '0.75rem', marginTop: '0.75rem', overflow: 'auto', maxHeight: 220 }}>
            {result}
          </pre>
        )}
      </div>
    </div>
  );
}
