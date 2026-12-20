import Link from 'next/link';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { ApplicationsListClient } from './ApplicationsListClient';

export default function ApplicationsPage() {
  return (
    <>
      <Breadcrumbs items={[{ label: 'Asset catalog', href: '/' }, { label: 'Applications' }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Applications</h1>
            <p className="page-subtitle">
              AI services and deployed endpoints. Version endpoint URLs, verify reachability, and archive when retired.
            </p>
          </div>
          <HelpIcon title="Applications help">
            <p>
              Register inference services, APIs, or internal apps. Add versions with an endpoint URL and deployment
              environment. Use search and tags for discovery; archive from the detail page when an app is no longer active.
            </p>
          </HelpIcon>
        </div>
        <Link href="/applications/new" className="btn btn-primary">
          Register application
        </Link>
      </header>

      <ApplicationsListClient />
    </>
  );
}
