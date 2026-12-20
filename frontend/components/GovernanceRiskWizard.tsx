'use client';

import { useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';

type Tier = 'minimal' | 'limited' | 'high' | 'unacceptable';

const TIER_LABELS: Record<Tier, string> = {
  minimal: 'Minimal risk',
  limited: 'Limited risk',
  high: 'High risk',
  unacceptable: 'Unacceptable risk',
};

function tierFromStored(v: string | null | undefined): Tier {
  const s = (v || '').toLowerCase();
  if (s === 'limited' || s === 'high' || s === 'unacceptable') return s;
  return 'minimal';
}

export function GovernanceRiskWizard(props: {
  assetKind: 'model' | 'application' | 'tool';
  assetId: string;
  initialRisk: string | null | undefined;
  initialAttestation: Record<string, unknown> | null | undefined;
}) {
  const [edition, setEdition] = useState<string>('community');
  const [step, setStep] = useState(1);
  const [tier, setTier] = useState<Tier>(() => tierFromStored(props.initialRisk));
  const [ownerAttested, setOwnerAttested] = useState(
    Boolean(props.initialAttestation && props.initialAttestation.owner_attested === true)
  );
  const [dpiaRef, setDpiaRef] = useState(String(props.initialAttestation?.dpia_reference ?? ''));
  const [reviewer, setReviewer] = useState(String(props.initialAttestation?.reviewer_email ?? ''));
  const [notes, setNotes] = useState(String(props.initialAttestation?.notes ?? ''));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let c = false;
    void api.getEdition().then((e) => {
      if (!c) setEdition(e.edition);
    });
    return () => {
      c = true;
    };
  }, []);

  const requiresStrongAttestation = tier === 'high' || tier === 'unacceptable';

  const attestationPayload = useMemo(
    () => ({
      owner_attested: ownerAttested,
      dpia_reference: dpiaRef.trim() || undefined,
      reviewer_email: reviewer.trim() || undefined,
      notes: notes.trim() || undefined,
      wizard_completed_at: new Date().toISOString(),
    }),
    [ownerAttested, dpiaRef, reviewer, notes]
  );

  if (edition !== 'enterprise') {
    return null;
  }

  async function save() {
    setErr(null);
    setMsg(null);
    if (requiresStrongAttestation && !ownerAttested) {
      setErr('High and unacceptable tiers require owner attestation.');
      return;
    }
    setBusy(true);
    try {
      const risk = tier;
      const gov = { ...attestationPayload };
      if (props.assetKind === 'model') {
        await api.patchModel(props.assetId, { eu_ai_act_risk_category: risk, governance_attestation: gov });
      } else if (props.assetKind === 'application') {
        await api.patchApplication(props.assetId, { eu_ai_act_risk_category: risk, governance_attestation: gov });
      } else {
        await api.patchTool(props.assetId, { eu_ai_act_risk_category: risk, governance_attestation: gov });
      }
      setMsg('Risk classification and attestation saved.');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
      <p className="section-label">Risk &amp; attestation (EU AI Act–style tiering)</p>
      <p className="cell-muted" style={{ fontSize: '0.85rem', marginTop: 0 }}>
        Stepwise classification for <span className="mono">{props.assetKind}</span> assets. Editors can save; viewers see read-only metadata above.
      </p>

      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem' }}>
        {[1, 2].map((s) => (
          <button
            key={s}
            type="button"
            className="btn btn-ghost btn-sm"
            style={{
              opacity: step === s ? 1 : 0.65,
              borderBottom: step === s ? '2px solid var(--primary)' : undefined,
              borderRadius: 0,
            }}
            onClick={() => setStep(s)}
          >
            Step {s}: {s === 1 ? 'Risk tier' : 'Attestation'}
          </button>
        ))}
      </div>

      {step === 1 && (
        <div style={{ display: 'grid', gap: '0.5rem' }}>
          <span className="cell-muted" style={{ fontSize: '0.8rem' }}>
            Select the closest risk tier. Higher tiers require explicit owner attestation in step 2.
          </span>
          {(Object.keys(TIER_LABELS) as Tier[]).map((t) => (
            <label key={t} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
              <input type="radio" name="risk-tier" checked={tier === t} onChange={() => setTier(t)} />
              <span style={{ fontSize: '0.9rem' }}>{TIER_LABELS[t]}</span>
            </label>
          ))}
          <button type="button" className="btn btn-primary btn-sm" style={{ justifySelf: 'start' }} onClick={() => setStep(2)}>
            Continue to attestation
          </button>
        </div>
      )}

      {step === 2 && (
        <div style={{ display: 'grid', gap: '0.65rem', maxWidth: 480 }}>
          <label style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <input type="checkbox" checked={ownerAttested} onChange={(e) => setOwnerAttested(e.target.checked)} />
            <span style={{ fontSize: '0.875rem' }}>Owner / product attestation recorded</span>
          </label>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>DPIA or assessment reference</span>
            <input className="input" value={dpiaRef} onChange={(e) => setDpiaRef(e.target.value)} placeholder="Ticket, doc link, or ID" />
          </label>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Reviewer email</span>
            <input className="input" value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="risk@example.com" />
          </label>
          <label>
            <span className="cell-muted" style={{ fontSize: '0.75rem' }}>Notes</span>
            <textarea className="input" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </label>
          {requiresStrongAttestation && !ownerAttested && (
            <p style={{ fontSize: '0.8rem', color: 'var(--danger)' }}>Owner attestation is required for this tier.</p>
          )}
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setStep(1)}>
              Back
            </button>
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => void save()}>
              {busy ? 'Saving…' : 'Save to catalog'}
            </button>
          </div>
        </div>
      )}

      {msg && <p className="cell-muted" style={{ fontSize: '0.85rem' }}>{msg}</p>}
      {err && <p style={{ fontSize: '0.85rem', color: 'var(--danger)' }}>{err}</p>}
    </div>
  );
}
