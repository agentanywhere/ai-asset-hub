import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import type { Dataset } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { AssetRecommendationsPanel } from '@/components/AssetRecommendationsPanel';
import { DatasetActions } from './DatasetActions';

export default async function DatasetDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  let dataset: Dataset | null = null;
  try {
    dataset = await api.getDataset(id, cookie);
  } catch {
    // 404
  }

  if (!dataset) {
    return (
      <div className="page-header">
        <h1 className="page-title">Dataset not found</h1>
        <Link href="/datasets" className="btn btn-ghost" style={{ marginTop: '1rem' }}>
          Back to datasets
        </Link>
      </div>
    );
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Datasets', href: '/datasets' }, { label: dataset.name }]} />
      <header className="page-header">
        <h1 className="page-title">{dataset.name}</h1>
        <p className="page-subtitle">{dataset.description || 'No description'}</p>
      </header>

      <p className="section-label">Metadata</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
          <dt className="text-muted">ID</dt>
          <dd className="mono" style={{ fontSize: '0.9rem' }}>{dataset.id}</dd>
          <dt className="text-muted">Owner</dt>
          <dd>{dataset.owner ?? '—'}</dd>
          <dt className="text-muted">Tags</dt>
          <dd>{(dataset.tags?.length ?? 0) > 0 ? (dataset.tags ?? []).join(', ') : '—'}</dd>
          <dt className="text-muted">Created</dt>
          <dd><DateTime value={dataset.created_at} /></dd>
        </dl>
      </div>

      <AssetRecommendationsPanel assetType="dataset" assetId={dataset.id} />

      <DatasetActions
        datasetId={dataset.id}
        datasetName={dataset.name}
        versions={dataset.versions ?? []}
      />
    </>
  );
}
