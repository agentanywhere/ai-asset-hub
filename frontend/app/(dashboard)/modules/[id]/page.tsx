import Link from 'next/link';
import { cookies } from 'next/headers';
import { api, type ModuleAsset, type ModuleVersion } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';
import { ModuleActions } from './ModuleActions';
import { AssetRecommendationsPanel } from '@/components/AssetRecommendationsPanel';

async function getModule(id: string, cookie: string | undefined): Promise<ModuleAsset | null> {
  try {
    return await api.getModule(id, cookie);
  } catch {
    return null;
  }
}

async function getVersions(id: string, cookie: string | undefined): Promise<ModuleVersion[]> {
  try {
    return await api.getModuleVersions(id, true, cookie);
  } catch {
    return [];
  }
}

export default async function ModuleDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  const [mod, versions] = await Promise.all([getModule(id, cookie), getVersions(id, cookie)]);
  let canEditSupplyChain = false;
  let isAdmin = false;
  try {
    const me = await api.getMe(cookie);
    canEditSupplyChain = me.role === 'editor' || me.role === 'admin';
    isAdmin = me.role === 'admin';
  } catch {
    canEditSupplyChain = false;
    isAdmin = false;
  }

  if (!mod) {
    return (
      <div className="page-header">
        <h1 className="page-title">Module not found</h1>
        <Link href="/modules" className="btn btn-ghost" style={{ marginTop: '1rem' }}>Back to modules</Link>
      </div>
    );
  }

  const latestStatus = versions[0]?.publish_status;

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Modules', href: '/modules' }, { label: mod.name }]} />
      <header className="page-header" style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', justifyContent: 'space-between', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.625rem', flexWrap: 'wrap' }}>
              <h1 className="page-title">{mod.name}</h1>
              <ApprovalStatusChip status={latestStatus === 'pending_approval' ? 'pending' : latestStatus} />
            </div>
            <p className="page-subtitle">{mod.description || 'No description'}</p>
          </div>
          <HelpIcon title="Module detail help">
            <p>
              <strong>Lifecycle</strong> — add a version, upload a package, then an admin approves. Status shows{' '}
              <code>pending_approval</code>, <code>approved</code>, or <code>rejected</code>. Promoting to published
              without approval surfaces <code>module.approval_required</code>.
            </p>
            <p>
              <strong>Approve / Reject</strong> appear only for <strong>admins</strong>. Editors upload packages and attach
              supply-chain metadata; consumers use <strong>Download</strong> on approved versions when policy allows.
            </p>
            <p>
              <strong>Supply chain</strong> — view checksum, SBOM, and verify Ed25519 signatures from the version panel.
            </p>
          </HelpIcon>
        </div>
      </header>

      <p className="section-label">Scope & metadata</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
          <dt className="text-muted">Org</dt><dd>{mod.org_scope ?? '—'}</dd>
          <dt className="text-muted">Project</dt><dd>{mod.project_scope ?? '—'}</dd>
          <dt className="text-muted">Owner</dt><dd>{mod.owner ?? '—'}</dd>
          <dt className="text-muted">Visibility</dt><dd>{mod.visibility}</dd>
          <dt className="text-muted">Tenant org</dt>
          <dd className="mono" style={{ fontSize: '0.8125rem' }}>{mod.organization_id ?? '—'}</dd>
          <dt className="text-muted">Tags</dt><dd>{(mod.tags?.length ?? 0) > 0 ? (mod.tags ?? []).join(', ') : '—'}</dd>
        </dl>
      </div>

      <ModuleActions
        moduleId={id}
        moduleName={mod.name}
        versions={versions}
        archivedAt={mod.archived_at}
        isAdmin={isAdmin}
        canEditSupplyChain={canEditSupplyChain}
      />

      <AssetRecommendationsPanel assetType="module" assetId={mod.id} />
    </>
  );
}
