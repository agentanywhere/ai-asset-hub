import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { SearchForm } from '@/components/SearchForm';
import { SavedSearches } from '@/components/SavedSearches';
import { HelpIcon } from '@/components/HelpIcon';

const assetTypeLabels: Record<string, string> = {
  model: 'Model',
  dataset: 'Dataset',
  prompt: 'Prompt',
  application: 'Application',
  tool: 'Tool',
  artifact: 'Artifact',
  module: 'Module',
};

function assetHref(item: { asset_type: string; id: string }): string | null {
  switch (item.asset_type) {
    case 'model':
      return `/models/${item.id}`;
    case 'dataset':
      return `/datasets/${item.id}`;
    case 'prompt':
      return `/prompts/${item.id}`;
    case 'artifact':
      return `/artifacts/${item.id}`;
    case 'module':
      return `/modules/${item.id}`;
    default:
      return null;
  }
}

export default async function SearchPage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; asset_type?: string; owner?: string; tag?: string; semantic?: string }>;
}) {
  const params = await searchParams;
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  const semantic = params.semantic === 'true' || params.semantic === '1';
  let results: Awaited<ReturnType<typeof api.search>> = [];
  let semanticFallback: 'not_configured' | 'no_matches' | null = null;
  try {
    ({ results, semanticFallback } = await api.searchWithFallback(
      {
        q: params.q,
        asset_type: params.asset_type || undefined,
        owner: params.owner || undefined,
        tag: params.tag || undefined,
        semantic: semantic || undefined,
        limit: 50,
      },
      cookie,
    ));
  } catch {
    results = [];
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Search' }]} />
      <header className="page-header page-header--with-icon">
        <div>
          <h1 className="page-title">Global asset search</h1>
          <p className="page-subtitle">
            One query across models, datasets, prompts, applications, tools, artifacts, and internal modules. Filter or use
            semantic search when enabled.
          </p>
        </div>
        <HelpIcon title="Global search help">
          <p>
            <strong>Results</strong> open the right registry (e.g. modules go to the internal module detail page). Use{' '}
            <strong>Saved searches</strong> below to store frequent queries.
          </p>
          <p>
            <strong>Semantic</strong> ranks by embedding similarity; it needs configuration plus backfill. See the help
            icon on Search &amp; filters for details.
          </p>
        </HelpIcon>
      </header>

      <SearchForm
        initialQ={params.q}
        initialAssetType={params.asset_type}
        initialOwner={params.owner}
        initialTag={params.tag}
        initialSemantic={semantic}
      />

      <SavedSearches
        currentParams={{
          q: params.q,
          asset_type: params.asset_type,
          owner: params.owner,
          tag: params.tag,
        }}
      />

      {semanticFallback && (
        <div className="card content-card" role="status" data-testid="semantic-fallback-notice">
          <p>
            {semanticFallback === 'not_configured' ? (
              <>
                Semantic search is disabled: <code>OPENAI_API_KEY</code> is not set on the API. Showing keyword
                results (every word must appear in the name or description).
              </>
            ) : (
              <>
                Semantic search found no matches. Embeddings may not be backfilled yet (
                <code>POST /api/v1/embed/backfill</code>). Showing keyword results instead.
              </>
            )}
          </p>
        </div>
      )}

      <p className="section-label">Results</p>
      {results.length === 0 ? (
        <div className="card content-card">
          <div className="empty-state">
            <p className="empty-state-title">No results</p>
            <p>Try a different query or clear filters. Load demo data from the Asset catalog to search sample assets.</p>
          </div>
        </div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Type</th>
                <th>Name</th>
                <th>Description</th>
                <th>Owner</th>
                <th>Tags</th>
              </tr>
            </thead>
            <tbody>
              {results.map((item) => {
                const href = assetHref(item);
                return (
                  <tr key={`${item.asset_type}-${item.id}`}>
                    <td>
                      <span className="badge badge-accent">{assetTypeLabels[item.asset_type] ?? item.asset_type}</span>
                    </td>
                    <td>
                      {href ? (
                        <Link href={href} className="cell-link" data-testid="asset-row-link">
                          {item.name}
                        </Link>
                      ) : (
                        <span className="cell-link">{item.name}</span>
                      )}
                    </td>
                    <td className="cell-muted search-result-desc">{item.description ?? '—'}</td>
                    <td className="cell-muted">{item.owner ?? '—'}</td>
                    <td>
                      {(item.tags?.length ?? 0) > 0
                        ? (item.tags ?? []).map((t) => (
                            <span key={t} className="badge search-tag-gap">
                              {t}
                            </span>
                          ))
                        : '—'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
