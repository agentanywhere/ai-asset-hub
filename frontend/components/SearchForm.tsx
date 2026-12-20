'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { HelpIcon } from '@/components/HelpIcon';

export function SearchForm({
  initialQ,
  initialAssetType,
  initialOwner,
  initialTag,
  initialSemantic,
}: {
  initialQ?: string;
  initialAssetType?: string;
  initialOwner?: string;
  initialTag?: string;
  initialSemantic?: boolean;
}) {
  const router = useRouter();
  const [q, setQ] = useState(initialQ ?? '');
  const [assetType, setAssetType] = useState(initialAssetType ?? '');
  const [owner, setOwner] = useState(initialOwner ?? '');
  const [tag, setTag] = useState(initialTag ?? '');
  const [semantic, setSemantic] = useState(initialSemantic ?? false);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (assetType) params.set('asset_type', assetType);
    if (owner.trim()) params.set('owner', owner.trim());
    if (tag.trim()) params.set('tag', tag.trim());
    if (semantic) params.set('semantic', 'true');
    router.push(`/search?${params.toString()}`);
  }

  return (
    <form onSubmit={submit} className="card content-card discover-explain" data-testid="search-facets">
      <div className="search-form-head">
        <h2 className="content-card-title search-form-title">Search &amp; filters</h2>
        <HelpIcon title="Search filters help">
          <p>
            <strong>Keyword</strong> matches name and description. Combine with <strong>Type</strong> (including Module),
            <strong>Owner</strong>, and <strong>Tag</strong> to narrow results.
          </p>
          <p>
            <strong>Semantic</strong> uses embeddings for similarity. Requires the API to be configured with{' '}
            <code>OPENAI_API_KEY</code> and a one-time admin backfill (<code>POST /api/v1/embed/backfill</code>).
          </p>
        </HelpIcon>
      </div>
      <div className="search-form-grid">
        <div>
          <label className="label">Keyword</label>
          <input
            type="search"
            className="input"
            placeholder="e.g. fraud, marketing, RAG"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Search query"
          />
        </div>
        <div>
          <label className="label">Type</label>
          <select className="input" value={assetType} onChange={(e) => setAssetType(e.target.value)}>
            <option value="">All</option>
            <option value="model">Model</option>
            <option value="dataset">Dataset</option>
            <option value="prompt">Prompt</option>
            <option value="application">Application</option>
            <option value="tool">Tool</option>
            <option value="artifact">Artifact</option>
            <option value="module">Module</option>
          </select>
        </div>
        <div>
          <label className="label">Owner</label>
          <input
            type="text"
            className="input search-form-narrow"
            placeholder="owner"
            value={owner}
            onChange={(e) => setOwner(e.target.value)}
          />
        </div>
        <div>
          <label className="label">Tag</label>
          <input
            type="text"
            className="input search-form-narrow"
            placeholder="tag"
            value={tag}
            onChange={(e) => setTag(e.target.value)}
          />
        </div>
        <div className="search-form-semantic">
          <input
            type="checkbox"
            id="semantic"
            checked={semantic}
            onChange={(e) => setSemantic(e.target.checked)}
          />
          <label htmlFor="semantic" className="label">
            Semantic
          </label>
        </div>
        <button type="submit" className="btn btn-primary">
          Search
        </button>
      </div>
    </form>
  );
}
