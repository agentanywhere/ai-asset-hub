import Link from 'next/link';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { ArtifactsListClient } from './ArtifactsListClient';

export default function ArtifactsPage() {
  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Artifacts' }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Artifacts</h1>
            <p className="page-subtitle">
              Model files, embeddings, checkpoints. Version binaries, verify checksums, and download per version.
            </p>
          </div>
          <HelpIcon title="Artifacts help">
            <p>
              <strong>List view</strong> — search, filter, and paginate. The File column shows the current
              denormalised pointer size. Open a row for version history and per-version upload.
            </p>
            <p>
              <strong>Workflow</strong> — Register → Add version → Upload content on that version. The asset-level
              storage pointer tracks the latest uploaded version for compatibility.
            </p>
          </HelpIcon>
        </div>
        <Link href="/artifacts/new" className="btn btn-primary">
          Register artifact
        </Link>
      </header>

      <ArtifactsListClient />
    </>
  );
}
