import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import type { Application } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { AssetRecommendationsPanel } from '@/components/AssetRecommendationsPanel';
import { GovernanceRiskWizard } from '@/components/GovernanceRiskWizard';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';
import { HelpIcon } from '@/components/HelpIcon';
import { ApplicationActions } from './ApplicationActions';

export default async function ApplicationDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  let app: Application | null = null;
  try {
    app = await api.getApplication(id, cookie);
  } catch {
    // 404
  }

  if (!app) {
    return (
      <div className="page-header">
        <h1 className="page-title">Application not found</h1>
        <Link href="/applications" className="btn btn-ghost" style={{ marginTop: '1rem' }}>
          Back
        </Link>
      </div>
    );
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Applications', href: '/applications' }, { label: app.name }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.625rem', flexWrap: 'wrap' }}>
              <h1 className="page-title">{app.name}</h1>
              <ApprovalStatusChip status={app.approval_status} />
            </div>
            <p className="page-subtitle">{app.description || 'No description'}</p>
          </div>
          <HelpIcon title="Application detail help">
            <p>
              <strong>Metadata</strong> — identity and discovery fields. <strong>Versions</strong> — each version can
              record an endpoint URL, deployment environment, checksum, and lifecycle. Use <strong>Verify content</strong>
              to probe the endpoint. Edit metadata via <strong>Edit</strong>; archive when the service is retired.
            </p>
          </HelpIcon>
        </div>
      </header>

      <p className="section-label">Metadata</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
          <dt className="text-muted">ID</dt>
          <dd className="mono" style={{ fontSize: '0.9rem' }}>{app.id}</dd>
          <dt className="text-muted">Owner</dt>
          <dd>{app.owner ?? '—'}</dd>
          <dt className="text-muted">Task</dt>
          <dd>{app.task ?? '—'}</dd>
          <dt className="text-muted">Framework</dt>
          <dd>{app.framework ?? '—'}</dd>
          <dt className="text-muted">License</dt>
          <dd>{app.license ?? '—'}</dd>
          <dt className="text-muted">Status</dt>
          <dd>{app.status ?? '—'}</dd>
          <dt className="text-muted">Tags</dt>
          <dd>{(app.tags?.length ?? 0) > 0 ? (app.tags ?? []).join(', ') : '—'}</dd>
          <dt className="text-muted">Created</dt>
          <dd><DateTime value={app.created_at} /></dd>
          <dt className="text-muted">EU AI Act risk tier</dt>
          <dd>{app.eu_ai_act_risk_category ?? '—'}</dd>
          <dt className="text-muted">Governance attestation</dt>
          <dd className="cell-muted" style={{ fontSize: '0.85rem' }}>
            {app.governance_attestation ? JSON.stringify(app.governance_attestation) : '—'}
          </dd>
        </dl>
      </div>

      <GovernanceRiskWizard
        assetKind="application"
        assetId={app.id}
        initialRisk={app.eu_ai_act_risk_category}
        initialAttestation={app.governance_attestation}
      />

      <AssetRecommendationsPanel assetType="application" assetId={app.id} />

      <ApplicationActions
        applicationId={app.id}
        applicationName={app.name}
        versions={app.versions ?? []}
        archivedAt={app.archived_at}
      />
    </>
  );
}
