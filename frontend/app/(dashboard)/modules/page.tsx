import Link from 'next/link';
import { cookies } from 'next/headers';
import { api } from '@/lib/api';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { HelpIcon } from '@/components/HelpIcon';
import { ModuleExportButton } from '@/components/ModuleExportButton';
import { ModulesListClient } from './ModulesListClient';

async function getPendingCount(cookie: string | undefined): Promise<number> {
  try {
    const pending = await api.getPendingModuleApprovals(200, cookie);
    return pending.length;
  } catch {
    return 0;
  }
}

export default async function ModulesPage() {
  const cookieStore = await cookies();
  const cookie = cookieStore.get('auth_token')?.value ? `auth_token=${cookieStore.get('auth_token')!.value}` : undefined;
  let isAdmin = false;
  let pendingCount = 0;
  try {
    const me = await api.getMe(cookie);
    isAdmin = me.role === 'admin';
    if (isAdmin) pendingCount = await getPendingCount(cookie);
  } catch {
    isAdmin = false;
  }

  return (
    <>
      <Breadcrumbs items={[{ label: 'Dashboard', href: '/' }, { label: 'Modules' }]} />
      <header className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem' }}>
          <div>
            <h1 className="page-title">Internal modules</h1>
            <p className="page-subtitle">
              Governed private skill/module registry with approvals and audit trail.
            </p>
          </div>
          <HelpIcon title="Internal modules help">
            <p>
              <strong>What this is</strong> — a private registry for agent skills and shared modules, with org/project scope
              and visibility, separate from public model hubs.
            </p>
            <p>
              <strong>Typical flow</strong> — open a module, add a version, upload a package, then an admin approves. Only
              approved versions are meant for production use.
            </p>
            <p>
              <strong>Admins</strong> — use Pending approvals to review the queue. Audit history is available via the API
              (see Help → docs).
            </p>
          </HelpIcon>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'flex-start' }}>
          {isAdmin && <ModuleExportButton />}
          {isAdmin && (
            <Link href="/modules/pending" className="btn btn-ghost">
              Pending approvals
              <span className={pendingCount > 0 ? 'pending-count-chip pending-count-chip-hot' : 'pending-count-chip'}>
                {pendingCount}
              </span>
            </Link>
          )}
          <Link href="/modules/new" className="btn btn-primary">Create module</Link>
        </div>
      </header>

      <ModulesListClient />
    </>
  );
}
