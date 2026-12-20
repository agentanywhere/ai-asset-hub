import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import type { Artifact } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { AssetRecommendationsPanel } from '@/components/AssetRecommendationsPanel';
import { ApprovalStatusChip } from '@/components/asset/ApprovalStatusChip';
import { ArtifactActions } from './ArtifactActions';

async function getArtifact(id: string, cookie: string | undefined): Promise<Artifact | null> {
  try {
    return await api.getArtifact(id, cookie);
  } catch {
    return null;
  }
}

function formatSize(bytes: number | null): string {
  if (bytes == null) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

export default async function ArtifactDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  const artifact = await getArtifact(id, cookie);

  if (!artifact) {
    return (
      <div className="page-header">
        <h1 className="page-title">Artifact not found</h1>
        <Link href="/artifacts" className="btn btn-ghost" style={{ marginTop: '1rem' }}>
          Back to artifacts
        </Link>
      </div>
    );
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Artifacts', href: '/artifacts' }, { label: artifact.name }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.625rem', flexWrap: 'wrap' }}>
              <h1 className="page-title">{artifact.name}</h1>
              <ApprovalStatusChip status={artifact.approval_status} />
            </div>
            <p className="page-subtitle">{artifact.description || 'No description'}</p>
          </div>
          <HelpIcon title="Artifact detail help">
            <p>
              <strong>Metadata</strong> — identity and tags. <strong>Current file pointer</strong> — denormalised
              size/type for the latest uploaded version. <strong>Versions</strong> — upload or attach content per
              version; download and verify from the selected row.
            </p>
          </HelpIcon>
        </div>
      </header>

      <p className="section-label">Metadata</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
          <dt className="text-muted">ID</dt>
          <dd className="mono" style={{ fontSize: '0.9rem' }}>{artifact.id}</dd>
          <dt className="text-muted">Owner</dt>
          <dd>{artifact.owner ?? '—'}</dd>
          <dt className="text-muted">Type</dt>
          <dd>{artifact.type_ ?? '—'}</dd>
          <dt className="text-muted">Tags</dt>
          <dd>{(artifact.tags?.length ?? 0) > 0 ? (artifact.tags ?? []).join(', ') : '—'}</dd>
          <dt className="text-muted">Created</dt>
          <dd><DateTime value={artifact.created_at} /></dd>
        </dl>
      </div>

      <p className="section-label">Current file pointer</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        {artifact.storage_path ? (
          <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
            <dt className="text-muted">Size</dt>
            <dd>{formatSize(artifact.file_size)}</dd>
            <dt className="text-muted">Content type</dt>
            <dd>{artifact.content_type ?? '—'}</dd>
            <dt className="text-muted">Path</dt>
            <dd className="mono" style={{ fontSize: '0.8125rem' }}>{artifact.storage_path}</dd>
          </dl>
        ) : (
          <p className="cell-muted">No current file pointer. Upload content on a version below.</p>
        )}
      </div>

      <AssetRecommendationsPanel assetType="artifact" assetId={artifact.id} />

      <ArtifactActions
        artifactId={artifact.id}
        artifactName={artifact.name}
        versions={artifact.versions ?? []}
        archivedAt={artifact.archived_at}
      />
    </>
  );
}
