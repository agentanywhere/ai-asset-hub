import type { Model } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent } from '@/components/ui/card';

const CLASS_LABEL: Record<string, string> = {
  'sovereign-in-country': 'Sovereign · in-country',
  'sovereign-vpc': 'Sovereign · self-hostable (VPC / in-country)',
  'open-provenance': 'Open · maximum provenance',
  'hosted-external': 'Hosted · external',
};

function statusOf(model: Model): { label: string; bg: string; fg: string } {
  const raw = String((model.model_card as Record<string, unknown> | null)?.status ?? '').toUpperCase();
  if (raw === 'LIVE') return { label: 'LIVE', bg: 'var(--status-live-bg)', fg: 'var(--status-live-fg)' };
  if (raw === 'IN_DEV' || raw === 'IN-DEV') return { label: 'IN DEVELOPMENT', bg: 'var(--status-in-dev-bg)', fg: 'var(--status-in-dev-fg)' };
  return { label: raw || 'UNKNOWN', bg: 'var(--status-draft-bg)', fg: 'var(--status-draft-fg)' };
}

/** Flag emoji from an ISO-3166-1 alpha-2 code (e.g. "IN" → 🇮🇳). */
function flag(cc?: string | null): string {
  if (!cc || cc.length !== 2) return '';
  const A = 0x1f1e6;
  return String.fromCodePoint(A + (cc.toUpperCase().charCodeAt(0) - 65), A + (cc.toUpperCase().charCodeAt(1) - 65));
}

export function SovereigntyCard({ model }: { model: Model }) {
  const s = statusOf(model);
  const provenance = (model.model_card as Record<string, unknown> | null)?.provenance as
    | Record<string, unknown>
    | undefined;
  const base = provenance?.base_model as string | undefined;

  return (
    <>
      <p className="section-label">Sovereignty &amp; provenance</p>
      <Card className="content-card mb-6" style={{ marginBottom: '1.5rem' }}>
        <CardContent className="px-4">
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
            <Badge
              variant="outline"
              style={{ background: s.bg, color: s.fg, fontWeight: 600, textTransform: 'none' }}
              title="Honest lifecycle status"
            >
              {s.label}
            </Badge>
            {model.sovereignty_class && (
              <Badge variant="accent">
                {CLASS_LABEL[model.sovereignty_class] ?? model.sovereignty_class}
              </Badge>
            )}
          </div>
          <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
            <dt className="text-muted">Governed jurisdiction</dt>
            <dd>{model.jurisdiction ? `${flag(model.jurisdiction)} ${model.jurisdiction}` : '—'}</dd>
            <dt className="text-muted">Data residency</dt>
            <dd>{model.data_residency_region ?? '—'}</dd>
            <dt className="text-muted">Base model / origin</dt>
            <dd>{base ?? '—'}</dd>
            <dt className="text-muted">EU AI Act risk tier</dt>
            <dd>{model.eu_ai_act_risk_category ?? '—'}</dd>
            <dt className="text-muted">Data sensitivity</dt>
            <dd>{model.data_sensitivity ?? '—'}</dd>
          </dl>
          {provenance?.note ? (
            <p className="text-muted" style={{ fontSize: '0.8125rem', marginTop: '0.75rem' }}>
              {String(provenance.note)}
            </p>
          ) : null}
        </CardContent>
      </Card>
    </>
  );
}
