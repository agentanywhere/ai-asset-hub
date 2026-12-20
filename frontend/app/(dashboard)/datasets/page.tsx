import Link from 'next/link';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { DatasetsListClient } from './DatasetsListClient';

export default function DatasetsPage() {
  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Datasets' }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Dataset catalog</h1>
            <p className="page-subtitle">
              Training and RAG datasets. Version and control access.
            </p>
          </div>
          <HelpIcon title="Datasets help">
            Register datasets with name, description, owner, and tags. Add versions (type, format, storage path) from the dataset detail page. Editors and admins can create and update.
          </HelpIcon>
        </div>
        <Link href="/datasets/new" className="btn btn-primary">
          Register dataset
        </Link>
      </header>

      <DatasetsListClient />
    </>
  );
}
