import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import type { Tool } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { AssetRecommendationsPanel } from '@/components/AssetRecommendationsPanel';
import { GovernanceRiskWizard } from '@/components/GovernanceRiskWizard';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';
import { HelpIcon } from '@/components/HelpIcon';
import { ToolActions } from './ToolActions';

export default async function ToolDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  let tool: Tool | null = null;
  try {
    tool = await api.getTool(id, cookie);
  } catch {
    // 404
  }

  if (!tool) {
    return (
      <div className="page-header">
        <h1 className="page-title">Tool not found</h1>
        <Link href="/tools" className="btn btn-ghost" style={{ marginTop: '1rem' }}>
          Back
        </Link>
      </div>
    );
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Tools', href: '/tools' }, { label: tool.name }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.625rem', flexWrap: 'wrap' }}>
              <h1 className="page-title">{tool.name}</h1>
              <ApprovalStatusChip status={tool.approval_status} />
            </div>
            <p className="page-subtitle">{tool.description || 'No description'}</p>
          </div>
          <HelpIcon title="Tool detail help">
            <p>
              <strong>Type</strong> is rest or mcp. Each version can store an endpoint URL and deployment environment.
              Use verify to probe the endpoint; archive when the tool is retired.
            </p>
          </HelpIcon>
        </div>
      </header>

      <p className="section-label">Metadata</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
          <dt className="text-muted">ID</dt>
          <dd className="mono" style={{ fontSize: '0.9rem' }}>{tool.id}</dd>
          <dt className="text-muted">Type</dt>
          <dd>{tool.type_ ?? '—'}</dd>
          <dt className="text-muted">Owner</dt>
          <dd>{tool.owner ?? '—'}</dd>
          <dt className="text-muted">Task</dt>
          <dd>{tool.task ?? '—'}</dd>
          <dt className="text-muted">Framework</dt>
          <dd>{tool.framework ?? '—'}</dd>
          <dt className="text-muted">License</dt>
          <dd>{tool.license ?? '—'}</dd>
          <dt className="text-muted">Status</dt>
          <dd>{tool.status ?? '—'}</dd>
          <dt className="text-muted">Tags</dt>
          <dd>{(tool.tags?.length ?? 0) > 0 ? (tool.tags ?? []).join(', ') : '—'}</dd>
          <dt className="text-muted">Created</dt>
          <dd><DateTime value={tool.created_at} /></dd>
          <dt className="text-muted">EU AI Act risk tier</dt>
          <dd>{tool.eu_ai_act_risk_category ?? '—'}</dd>
          <dt className="text-muted">Governance attestation</dt>
          <dd className="cell-muted" style={{ fontSize: '0.85rem' }}>
            {tool.governance_attestation ? JSON.stringify(tool.governance_attestation) : '—'}
          </dd>
        </dl>
      </div>

      <GovernanceRiskWizard
        assetKind="tool"
        assetId={tool.id}
        initialRisk={tool.eu_ai_act_risk_category}
        initialAttestation={tool.governance_attestation}
      />

      <AssetRecommendationsPanel assetType="tool" assetId={tool.id} />

      <ToolActions
        toolId={tool.id}
        toolName={tool.name}
        versions={tool.versions ?? []}
        archivedAt={tool.archived_at}
      />
    </>
  );
}
