import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import type { Model } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { LineagePanel } from '@/components/LineagePanel';
import { AssetRecommendationsPanel } from '@/components/AssetRecommendationsPanel';
import { GovernanceRiskWizard } from '@/components/GovernanceRiskWizard';
import { SovereigntyCard } from '@/components/SovereigntyCard';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';
import { MlflowPushButton } from '@/components/MlflowPushButton';
import { ModelActions } from './ModelActions';

export default async function ModelDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  let model: Model | null = null;
  try {
    model = await api.getModel(id, cookie);
  } catch {
    // 404 handled below
  }

  if (!model) {
    return (
      <div className="page-header">
        <h1 className="page-title">Model not found</h1>
        <Link href="/models" className="btn btn-ghost" style={{ marginTop: '1rem' }}>
          Back to models
        </Link>
      </div>
    );
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Models', href: '/models' }, { label: model.name }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.625rem', flexWrap: 'wrap' }}>
            <h1 className="page-title">{model.name}</h1>
            <ApprovalStatusChip status={model.approval_status} />
          </div>
          <p className="page-subtitle">{model.description || 'No description'}</p>
        </div>
      </header>

      <p className="section-label">Metadata</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
          <dt className="text-muted">ID</dt>
          <dd className="mono" style={{ fontSize: '0.9rem' }}>{model.id}</dd>
          <dt className="text-muted">Owner</dt>
          <dd>{model.owner ?? '—'}</dd>
          <dt className="text-muted">License</dt>
          <dd>{model.license ?? '—'}</dd>
          <dt className="text-muted">Tags</dt>
          <dd>{(model.tags?.length ?? 0) > 0 ? (model.tags ?? []).join(', ') : '—'}</dd>
          <dt className="text-muted">Created</dt>
          <dd><DateTime value={model.created_at} /></dd>
          <dt className="text-muted">EU AI Act risk tier</dt>
          <dd>{model.eu_ai_act_risk_category ?? '—'}</dd>
          <dt className="text-muted">Governance attestation</dt>
          <dd className="cell-muted" style={{ fontSize: '0.85rem' }}>
            {model.governance_attestation ? JSON.stringify(model.governance_attestation) : '—'}
          </dd>
        </dl>
      </div>

      <SovereigntyCard model={model} />

      <GovernanceRiskWizard
        assetKind="model"
        assetId={model.id}
        initialRisk={model.eu_ai_act_risk_category}
        initialAttestation={model.governance_attestation}
      />

      {model.model_card && Object.keys(model.model_card).length > 0 && (
        <>
          <p className="section-label">Model card</p>
          <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
            <pre className="mono" style={{ whiteSpace: 'pre-wrap', fontSize: '0.8125rem', margin: 0 }}>
              {JSON.stringify(model.model_card, null, 2)}
            </pre>
          </div>
        </>
      )}

      <LineagePanel centerType="model" centerId={model.id} />

      <AssetRecommendationsPanel assetType="model" assetId={model.id} />

      <MlflowPushButton modelId={model.id} />

      <ModelActions
        modelId={model.id}
        modelName={model.name}
        versions={model.versions ?? []}
      />
    </>
  );
}
