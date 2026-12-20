import Link from 'next/link';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { PromptsListClient } from './PromptsListClient';

export default function PromptsPage() {
  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Prompts' }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Prompt library</h1>
            <p className="page-subtitle">
              Versioned prompts and templates. Evaluate and rollback.
            </p>
          </div>
          <HelpIcon title="Prompts help">
            Register prompts with name, description, owner, and tags. Add versions (template, variables) from the prompt detail page. Editors and admins can create and update.
          </HelpIcon>
        </div>
        <Link href="/prompts/new" className="btn btn-primary">
          Add prompt
        </Link>
      </header>

      <PromptsListClient />
    </>
  );
}
