import Link from 'next/link';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { ModelsListClient } from './ModelsListClient';

export default function ModelsPage() {
  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Models' }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Model registry</h1>
            <p className="page-subtitle">
              LLMs, embeddings, and fine-tuned models. Version and manage metadata.
            </p>
          </div>
          <HelpIcon title="Models help">
            Register models with name, description, owner, license, and tags. Add versions (e.g. framework, task) from the model detail page. Editors and admins can create and update.
          </HelpIcon>
        </div>
        <Link href="/models/new" className="btn btn-primary">
          Register model
        </Link>
      </header>

      <ModelsListClient />
    </>
  );
}
