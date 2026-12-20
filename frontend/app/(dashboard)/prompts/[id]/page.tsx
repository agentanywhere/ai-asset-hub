import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import type { Prompt } from '@/lib/api';
import { DateTime } from '@/components/DateTime';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { PromptPreviewPanel } from '@/components/PromptPreviewPanel';
import { AssetRecommendationsPanel } from '@/components/AssetRecommendationsPanel';
import { PromptActions } from './PromptActions';

export default async function PromptDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  let prompt: Prompt | null = null;
  try {
    prompt = await api.getPrompt(id, cookie);
  } catch {
    // 404
  }

  if (!prompt) {
    return (
      <div className="page-header">
        <h1 className="page-title">Prompt not found</h1>
        <Link href="/prompts" className="btn btn-ghost" style={{ marginTop: '1rem' }}>
          Back to prompts
        </Link>
      </div>
    );
  }

  const latest = prompt.versions?.[prompt.versions.length - 1];

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Prompts', href: '/prompts' }, { label: prompt.name }]} />
      <header className="page-header">
        <h1 className="page-title">{prompt.name}</h1>
        <p className="page-subtitle">{prompt.description || 'No description'}</p>
      </header>

      <p className="section-label">Metadata</p>
      <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
        <dl style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '0.5rem 2rem' }}>
          <dt className="text-muted">ID</dt>
          <dd className="mono" style={{ fontSize: '0.9rem' }}>{prompt.id}</dd>
          <dt className="text-muted">Owner</dt>
          <dd>{prompt.owner ?? '—'}</dd>
          <dt className="text-muted">Tags</dt>
          <dd>{(prompt.tags?.length ?? 0) > 0 ? (prompt.tags ?? []).join(', ') : '—'}</dd>
          <dt className="text-muted">Created</dt>
          <dd><DateTime value={prompt.created_at} /></dd>
        </dl>
      </div>

      {latest && (
        <>
          <p className="section-label">Latest version ({latest.version})</p>
          <div className="card content-card" style={{ marginBottom: '1.5rem' }}>
            <pre className="mono" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontSize: '0.875rem', margin: 0 }}>
              {latest.template}
            </pre>
            {(latest.variables?.length ?? 0) > 0 && (
              <p className="cell-muted" style={{ marginTop: '0.75rem', fontSize: '0.8125rem' }}>
                Variables: {(latest.variables ?? []).join(', ')}
              </p>
            )}
          </div>
        </>
      )}

      <PromptPreviewPanel promptId={prompt.id} />

      <AssetRecommendationsPanel assetType="prompt" assetId={prompt.id} />

      <PromptActions
        promptId={prompt.id}
        promptName={prompt.name}
        versions={prompt.versions ?? []}
      />
    </>
  );
}
